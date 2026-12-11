"""Academic research paper discovery via OpenAlex and arXiv APIs."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import httpx


def _reconstruct_openalex_abstract(inverted_idx: dict[str, list[int]] | None) -> str:
    if not inverted_idx:
        return ""
    words: dict[int, str] = {}
    for word, positions in inverted_idx.items():
        for pos in positions:
            words[pos] = word
    return " ".join(words[i] for i in sorted(words.keys()))[:1400]


async def search_academic_papers(query: str, source: str = "openalex", limit: int = 8) -> list[dict[str, Any]]:
    q = query.strip()
    if not q:
        return []

    if source == "arxiv":
        url = "https://export.arxiv.org/api/query"
        params = {"search_query": f"all:{q}", "start": 0, "max_results": limit}
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        papers: list[dict[str, Any]] = []
        for entry in root.findall("atom:entry", ns):
            eid = (entry.findtext("atom:id", "", ns) or "").strip()
            title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
            summary = " ".join((entry.findtext("atom:summary", "", ns) or "").split())
            published = (entry.findtext("atom:published", "", ns) or "")[:4]
            authors = [a.findtext("atom:name", "", ns) for a in entry.findall("atom:author", ns)]
            pdf_url = ""
            for link in entry.findall("atom:link", ns):
                if link.attrib.get("title") == "pdf":
                    pdf_url = link.attrib.get("href", "")
            papers.append({
                "external_id": eid,
                "source": "arxiv",
                "title": title,
                "authors": [a for a in authors if a][:6],
                "year": int(published) if published.isdigit() else 0,
                "abstract": summary,
                "url": eid,
                "pdf_url": pdf_url,
            })
        return papers

    # Default: OpenAlex open academic catalog
    url = "https://api.openalex.org/works"
    params = {"search": q, "per-page": limit}
    async with httpx.AsyncClient(timeout=20.0, headers={"User-Agent": "StudyMateAI/1.0 (mailto:support@studymate.local)"}) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
    data = resp.json()
    papers = []
    for w in data.get("results", []):
        authors = [a.get("author", {}).get("display_name", "") for a in w.get("authorships", [])]
        oa = w.get("open_access") or {}
        papers.append({
            "external_id": w.get("id", ""),
            "source": "openalex",
            "title": w.get("title") or "Untitled Paper",
            "authors": [a for a in authors if a][:6],
            "year": int(w.get("publication_year") or 0),
            "abstract": _reconstruct_openalex_abstract(w.get("abstract_inverted_index")),
            "url": w.get("doi") or w.get("id") or "",
            "pdf_url": oa.get("oa_url") or "",
        })
    return papers

