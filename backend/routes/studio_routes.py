"""AI PDF Transformation Studio (Smart Notes, Summarizer, Mind Map) and My Notes CRUD."""

from __future__ import annotations

import json
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.ai_service import generate_text
from backend.database import get_db, now_iso, parse_json_field, row_to_dict, rows_to_dicts
from backend.deps import award_xp_and_streak, handle_ai_exception, json_error, json_ok, read_json_body, require_ai_config, require_user
from backend.pdf_service import get_document_full_text


def _serialize_note(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "folder_id": row["folder_id"],
        "document_id": row["document_id"],
        "folder_name": row.get("folder_name", ""),
        "document_title": row.get("document_title", ""),
        "title": row["title"],
        "note_type": row["note_type"],
        "content_markdown": row["content_markdown"],
        "definitions": parse_json_field(row.get("definitions_json"), []),
        "examples": parse_json_field(row.get("examples_json"), []),
        "mindmap": parse_json_field(row.get("mindmap_json"), {}),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def list_notes(request: Request) -> JSONResponse:
    folder_id = request.query_params.get("folder_id")
    note_type = request.query_params.get("note_type")
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        sql = """
            SELECT n.*, f.name AS folder_name, COALESCE(d.title, '') AS document_title
            FROM notes n
            JOIN folders f ON f.id = n.folder_id
            LEFT JOIN documents d ON d.id = n.document_id
            WHERE n.user_id = ?
        """
        params: list[Any] = [user["id"]]
        if folder_id:
            sql += " AND n.folder_id = ?"
            params.append(int(folder_id))
        if note_type:
            sql += " AND n.note_type = ?"
            params.append(note_type)
        sql += " ORDER BY n.updated_at DESC"
        rows = rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())
    return json_ok({"notes": [_serialize_note(r) for r in rows]})


async def create_note(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    folder_id = body.get("folder_id")
    title = str(body.get("title", "")).strip()
    content = str(body.get("content_markdown", "")).strip()
    note_type = str(body.get("note_type", "custom")).strip()
    document_id = body.get("document_id")

    if not folder_id or not title:
        return json_error("Subject folder and note title are required.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        folder = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (int(folder_id), user["id"])).fetchone()
        if not folder:
            return json_error("Folder not found.", status_code=404)
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO notes (user_id, folder_id, document_id, title, note_type, content_markdown, definitions_json, examples_json, mindmap_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"], int(folder_id), document_id, title, note_type, content,
                json.dumps(body.get("definitions", [])), json.dumps(body.get("examples", [])),
                json.dumps(body.get("mindmap", {})), ts, ts,
            ),
        )
        row = row_to_dict(conn.execute("SELECT * FROM notes WHERE id = ?", (cur.lastrowid,)).fetchone())
        xp = award_xp_and_streak(conn, user["id"], "note_create", xp=15, minutes=5, metadata={"note_id": cur.lastrowid})
    return json_ok({"note": _serialize_note(row), "gamification": xp}, status_code=201)


async def update_note(request: Request) -> JSONResponse:
    note_id = int(request.path_params["note_id"])
    body = await read_json_body(request)
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        row = row_to_dict(conn.execute("SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, user["id"])).fetchone())
        if not row:
            return json_error("Note not found.", status_code=404)

        title = str(body.get("title", row["title"])).strip() or row["title"]
        content = str(body.get("content_markdown", row["content_markdown"]))
        conn.execute(
            "UPDATE notes SET title = ?, content_markdown = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (title, content, now_iso(), note_id, user["id"]),
        )
        updated = row_to_dict(
            conn.execute(
                "SELECT n.*, f.name AS folder_name FROM notes n JOIN folders f ON f.id = n.folder_id WHERE n.id = ?",
                (note_id,),
            ).fetchone()
        )
    return json_ok({"note": _serialize_note(updated)})


async def delete_note(request: Request) -> JSONResponse:
    note_id = int(request.path_params["note_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        cur = conn.execute("DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, user["id"]))
        if cur.rowcount == 0:
            return json_error("Note not found.", status_code=404)
    return json_ok({"ok": True})


async def download_note(request: Request) -> Response:
    note_id = int(request.path_params["note_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        row = row_to_dict(conn.execute("SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, user["id"])).fetchone())
        if not row:
            return json_error("Note not found.", status_code=404)
    safe_title = "".join(c if c.isalnum() or c in (" ", "-", "_") else "_" for c in row["title"]).strip() or "notes"
    md = f"# {row['title']}\n\n{row['content_markdown']}\n"
    return Response(
        md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_title}.md"'},
    )


async def generate_smart_notes(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    mode = str(body.get("mode", "smart_notes")).strip()
    if not doc_id:
        return json_error("Please select a PDF document.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (int(doc_id), user["id"])).fetchone())
        if not doc:
            return json_error("Document not found.", status_code=404)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err
        text, _ = get_document_full_text(conn, user["id"], doc["id"])
        if not text.strip():
            return json_error("No readable text was extracted from this PDF (it may be a scanned image PDF). Try Ask with Image instead.")

    prompts = {
        "smart_notes": (
            "Convert this study PDF into comprehensive, simplified Smart Notes for university students. "
            "Return valid JSON with keys: "
            "'title' (string), "
            "'content_markdown' (rich markdown with clear headings, subheadings, bullet points, highlighted key definitions, real-world examples, and a section of Examination-Oriented 2-mark & 5-mark Q&A), "
            "'definitions' (list of {term, definition}), "
            "'examples' (list of strings)."
        ),
        "summary_short": (
            "Create a concise high-yield Short Summary + key concepts + key terminology from this PDF. "
            "Return JSON: {'title': string, 'content_markdown': markdown string with Short Summary, Important Concepts, and Key Terminology glossary, 'definitions': [{term, definition}], 'examples': [strings]}."
        ),
        "summary_detailed": (
            "Create a thorough Detailed Summary covering every major mechanism, concept, and argument in this PDF, plus important concepts and key terminology. "
            "Return JSON: {'title': string, 'content_markdown': markdown string, 'definitions': [{term, definition}], 'examples': [strings]}."
        ),
        "summary_chapter": (
            "Create a Chapter-wise / Section-wise structured summary of this PDF, clearly separating each section/page topic, plus important concepts and key terminology. "
            "Return JSON: {'title': string, 'content_markdown': markdown string, 'definitions': [{term, definition}], 'examples': [strings]}."
        ),
    }
    instruction = prompts.get(mode, prompts["smart_notes"])
    prompt = f"{instruction}\n\nDocument Title: {doc['title']}\n\nDocument Content:\n{text}"

    try:
        result = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    title = str(result.get("title") or f"{doc['title']} — {mode.replace('_', ' ').title()}")
    content_md = str(result.get("content_markdown") or "")
    definitions = result.get("definitions") or []
    examples = result.get("examples") or []

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO notes (user_id, folder_id, document_id, title, note_type, content_markdown, definitions_json, examples_json, mindmap_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, ?)
            """,
            (user["id"], doc["folder_id"], doc["id"], title, mode, content_md, json.dumps(definitions), json.dumps(examples), ts, ts),
        )
        row = row_to_dict(
            conn.execute(
                "SELECT n.*, f.name AS folder_name, d.title AS document_title FROM notes n JOIN folders f ON f.id = n.folder_id LEFT JOIN documents d ON d.id = n.document_id WHERE n.id = ?",
                (cur.lastrowid,),
            ).fetchone()
        )
        xp = award_xp_and_streak(conn, user["id"], "ai_notes_generated", xp=30, minutes=10, metadata={"note_id": cur.lastrowid})
    return json_ok({"note": _serialize_note(row), "gamification": xp}, status_code=201)


async def generate_mindmap(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    if not doc_id:
        return json_error("Please select a PDF document.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (int(doc_id), user["id"])).fetchone())
        if not doc:
            return json_error("Document not found.", status_code=404)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err
        text, _ = get_document_full_text(conn, user["id"], doc["id"])
        if not text.strip():
            return json_error("No readable text extracted from this PDF.")

    prompt = (
        "Convert this study document into a hierarchical visual Mind Map JSON for interactive exploration. "
        "Return valid JSON with key 'root': {'label': string, 'summary': string, 'children': [ "
        "{'label': string, 'summary': string, 'children': [{'label': string, 'summary': string}]} ]}. "
        "Include 4-6 main branches and 2-4 sub-nodes per branch.\n\n"
        f"Document: {doc['title']}\n\n{text}"
    )
    try:
        mindmap = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    title = f"{doc['title']} — Mind Map"
    root = mindmap.get("root", mindmap)
    md_lines = [f"# {root.get('label', doc['title'])}", "", root.get("summary", ""), ""]
    for branch in root.get("children", []):
        md_lines.append(f"## {branch.get('label', '')}")
        if branch.get("summary"):
            md_lines.append(branch["summary"])
        for leaf in branch.get("children", []):
            md_lines.append(f"- **{leaf.get('label', '')}**: {leaf.get('summary', '')}")
        md_lines.append("")

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO notes (user_id, folder_id, document_id, title, note_type, content_markdown, definitions_json, examples_json, mindmap_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'mindmap', ?, '[]', '[]', ?, ?, ?)
            """,
            (user["id"], doc["folder_id"], doc["id"], title, "\n".join(md_lines), json.dumps({"root": root}), ts, ts),
        )
        row = row_to_dict(
            conn.execute(
                "SELECT n.*, f.name AS folder_name, d.title AS document_title FROM notes n JOIN folders f ON f.id = n.folder_id LEFT JOIN documents d ON d.id = n.document_id WHERE n.id = ?",
                (cur.lastrowid,),
            ).fetchone()
        )
        xp = award_xp_and_streak(conn, user["id"], "mindmap_generated", xp=25, minutes=8, metadata={"note_id": cur.lastrowid})
    return json_ok({"note": _serialize_note(row), "gamification": xp}, status_code=201)


studio_routes = [
    Route("/api/studio/notes", list_notes, methods=["GET"]),
    Route("/api/studio/notes", create_note, methods=["POST"]),
    Route("/api/studio/notes/{note_id:int}", update_note, methods=["PUT"]),
    Route("/api/studio/notes/{note_id:int}", delete_note, methods=["DELETE"]),
    Route("/api/studio/notes/{note_id:int}/download", download_note, methods=["GET"]),
    Route("/api/studio/transform/notes", generate_smart_notes, methods=["POST"]),
    Route("/api/studio/transform/mindmap", generate_mindmap, methods=["POST"]),
]

