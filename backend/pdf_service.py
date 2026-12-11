"""PDF extraction, chunking, and subject-scoped RAG retrieval."""

from __future__ import annotations

from collections import Counter
import math
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from backend.database import now_iso

_STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were",
    "will", "with", "this", "these", "those", "which", "who", "whom", "what", "when",
    "where", "why", "how", "can", "could", "should", "would", "may", "might", "into",
})


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP_WORDS and len(t) > 1]


def _tfidf_cosine_scores(docs: list[str], query: str) -> list[float]:
    """Lightweight pure-Python TF-IDF cosine similarity for serverless environments."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        q_raw = re.findall(r"\w+", query.lower())
        return [sum(1 for t in q_raw if t in d.lower()) / max(len(q_raw), 1) for d in docs]

    doc_tokens = [_tokenize(d) for d in docs]
    all_docs = doc_tokens + [q_tokens]
    n_docs = len(all_docs)

    df: Counter[str] = Counter()
    for tokens in all_docs:
        for term in set(tokens):
            df[term] += 1

    def vec(tokens: list[str]) -> tuple[dict[str, float], float]:
        tf = Counter(tokens)
        v: dict[str, float] = {}
        norm_sq = 0.0
        for term, count in tf.items():
            idf = math.log((1 + n_docs) / (1 + df[term])) + 1.0
            w = (1.0 + math.log(count)) * idf
            v[term] = w
            norm_sq += w * w
        return v, math.sqrt(norm_sq)

    q_vec, q_norm = vec(q_tokens)
    if q_norm == 0.0:
        return [0.0] * len(docs)

    scores: list[float] = []
    for tokens in doc_tokens:
        d_vec, d_norm = vec(tokens)
        if d_norm == 0.0:
            scores.append(0.0)
            continue
        dot = sum(w * d_vec.get(term, 0.0) for term, w in q_vec.items())
        scores.append(dot / (q_norm * d_norm))
    return scores


def extract_pdf_pages(file_path: Path) -> tuple[int, list[dict[str, Any]]]:
    """Extract text page by page from a PDF file."""
    reader = PdfReader(str(file_path))
    pages: list[dict[str, Any]] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        cleaned = re.sub(r"[ \t]+", " ", text).strip()
        pages.append({"page_number": idx, "text": cleaned})
    return len(reader.pages), pages


def chunk_pages(pages: list[dict[str, Any]], max_chars: int = 1100, overlap: int = 180) -> list[dict[str, Any]]:
    """Split extracted PDF pages into overlapping semantic chunks preserving page numbers."""
    chunks: list[dict[str, Any]] = []
    chunk_idx = 0
    for page in pages:
        page_num = page["page_number"]
        text = page["text"]
        if not text:
            continue
        start = 0
        text_len = len(text)
        while start < text_len:
            end = min(start + max_chars, text_len)
            if end < text_len:
                # Prefer breaking at sentence or newline boundary
                boundary = max(text.rfind(". ", start + max_chars // 2, end), text.rfind("\n", start + max_chars // 2, end))
                if boundary > start:
                    end = boundary + 1
            segment = text[start:end].strip()
            if segment:
                chunks.append({
                    "page_number": page_num,
                    "chunk_index": chunk_idx,
                    "content": segment,
                })
                chunk_idx += 1
            if end >= text_len:
                break
            start = max(end - overlap, start + 1)
    return chunks


def index_document_in_db(conn: Any, user_id: int, document_id: int, folder_id: int, file_path: Path) -> tuple[int, int]:
    """Extract PDF pages, store chunks in DB, and update document metadata."""
    page_count, pages = extract_pdf_pages(file_path)
    chunks = chunk_pages(pages)
    conn.execute("DELETE FROM document_chunks WHERE document_id = ? AND user_id = ?", (document_id, user_id))
    ts = now_iso()
    for ch in chunks:
        conn.execute(
            """
            INSERT INTO document_chunks (user_id, document_id, folder_id, page_number, chunk_index, content, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, document_id, folder_id, ch["page_number"], ch["chunk_index"], ch["content"], ts),
        )
    status = "extracted" if chunks else "empty_or_scanned"
    conn.execute(
        "UPDATE documents SET page_count = ?, extracted_text_status = ?, updated_at = ? WHERE id = ? AND user_id = ?",
        (page_count, status, ts, document_id, user_id),
    )
    return page_count, len(chunks)


def get_folder_descendant_ids(conn: Any, user_id: int, folder_id: int) -> list[int]:
    """Collect a folder and all its subfolders recursively for subject-scoped RAG."""
    rows = conn.execute("SELECT id, parent_id FROM folders WHERE user_id = ?", (user_id,)).fetchall()
    children_map: dict[int | None, list[int]] = {}
    for r in rows:
        children_map.setdefault(r["parent_id"], []).append(r["id"])
    result = [folder_id]
    queue = [folder_id]
    while queue:
        curr = queue.pop(0)
        for child in children_map.get(curr, []):
            if child not in result:
                result.append(child)
                queue.append(child)
    return result


def get_document_full_text(conn: Any, user_id: int, document_id: int, max_chars: int = 36000) -> tuple[str, list[dict[str, Any]]]:
    """Return ordered document text with page markers for AI Studio transformations."""
    rows = conn.execute(
        """
        SELECT page_number, content
        FROM document_chunks
        WHERE user_id = ? AND document_id = ?
        ORDER BY page_number ASC, chunk_index ASC
        """,
        (user_id, document_id),
    ).fetchall()
    parts: list[str] = []
    pages_summary: list[dict[str, Any]] = []
    total = 0
    for r in rows:
        block = f"[Page {r['page_number']}]\n{r['content']}\n"
        if total + len(block) > max_chars:
            break
        parts.append(block)
        pages_summary.append({"page": r["page_number"], "excerpt": r["content"][:180]})
        total += len(block)
    return "\n".join(parts), pages_summary


def retrieve_relevant_chunks(
    conn: Any,
    user_id: int,
    query: str,
    folder_id: int | None = None,
    document_id: int | None = None,
    top_k: int = 6,
) -> list[dict[str, Any]]:
    """Retrieve top-k relevant document chunks using TF-IDF cosine similarity + keyword boost."""
    sql = """
        SELECT c.id, c.document_id, c.folder_id, c.page_number, c.chunk_index, c.content, c.embedding_json,
               d.title AS document_title, d.original_filename
        FROM document_chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE c.user_id = ?
    """
    params: list[Any] = [user_id]
    if document_id is not None:
        sql += " AND c.document_id = ?"
        params.append(document_id)
    elif folder_id is not None:
        folder_ids = get_folder_descendant_ids(conn, user_id, folder_id)
        placeholders = ",".join("?" for _ in folder_ids)
        sql += f" AND c.folder_id IN ({placeholders})"
        params.extend(folder_ids)

    rows = conn.execute(sql, tuple(params)).fetchall()
    if not rows:
        return []

    docs = [r["content"] for r in rows]
    if not query.strip():
        return [
            {
                "chunk_id": r["id"],
                "document_id": r["document_id"],
                "document_title": r["document_title"],
                "filename": r["original_filename"],
                "page_number": r["page_number"],
                "content": r["content"],
                "score": 1.0,
            }
            for r in rows[:top_k]
        ]

    sims = _tfidf_cosine_scores(docs, query)
    ranked_indices = sorted(range(len(sims)), key=lambda i: sims[i], reverse=True)[:top_k]
    results: list[dict[str, Any]] = []
    for idx in ranked_indices:
        score = float(sims[idx])
        r = rows[idx]
        if score <= 0.01 and len(results) >= 2:
            continue
        results.append({
            "chunk_id": r["id"],
            "document_id": r["document_id"],
            "document_title": r["document_title"],
            "filename": r["original_filename"],
            "page_number": r["page_number"],
            "content": r["content"],
            "score": round(score, 4),
        })
    return results

