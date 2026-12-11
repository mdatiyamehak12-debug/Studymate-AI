"""PDF extraction, chunking, and subject-scoped RAG retrieval."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.database import now_iso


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

    try:
        vectorizer = TfidfVectorizer(stop_words="english", max_features=8000)
        matrix = vectorizer.fit_transform(docs + [query])
        sims = cosine_similarity(matrix[-1], matrix[:-1]).flatten()
    except ValueError:
        # Fallback if all tokens are stop words
        q_terms = {t.lower() for t in re.findall(r"\w+", query)}
        sims = np.array([
            sum(1 for t in q_terms if t in d.lower()) / max(len(q_terms), 1)
            for d in docs
        ])

    ranked_indices = np.argsort(sims)[::-1][:top_k]
    results: list[dict[str, Any]] = []
    for idx in ranked_indices:
        score = float(sims[idx])
        r = rows[int(idx)]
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

