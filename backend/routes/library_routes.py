"""My Library routes: subject folders, subfolders/units, PDF upload, preview, download, search, sort."""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from backend.config import MAX_PDF_SIZE_BYTES, UPLOADS_DIR
from backend.database import get_db, now_iso, parse_json_field, row_to_dict, rows_to_dicts
from backend.deps import award_xp_and_streak, json_error, json_ok, read_json_body, require_user
from backend.pdf_service import index_document_in_db
from backend.security import ensure_within_dir, safe_filename, validate_pdf_bytes


def _serialize_doc(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": doc["id"],
        "folder_id": doc["folder_id"],
        "title": doc["title"],
        "original_filename": doc["original_filename"],
        "file_size": doc["file_size"],
        "page_count": doc["page_count"],
        "tags": parse_json_field(doc.get("tags_json"), []),
        "description": doc.get("description", ""),
        "extracted_text_status": doc.get("extracted_text_status", "pending"),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "preview_url": f"/api/library/documents/{doc['id']}/file",
        "download_url": f"/api/library/documents/{doc['id']}/file?download=1",
    }


async def list_folders(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        folders = rows_to_dicts(
            conn.execute(
                """
                SELECT f.*,
                    (SELECT COUNT(*) FROM documents d WHERE d.folder_id = f.id AND d.user_id = f.user_id) AS document_count,
                    (SELECT COUNT(*) FROM notes n WHERE n.folder_id = f.id AND n.user_id = f.user_id) AS note_count
                FROM folders f
                WHERE f.user_id = ?
                ORDER BY f.parent_id IS NOT NULL, f.name COLLATE NOCASE ASC
                """,
                (user["id"],),
            ).fetchall()
        )
    return json_ok({"folders": folders})


async def create_folder(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    name = str(body.get("name", "")).strip()
    parent_id = body.get("parent_id")
    description = str(body.get("description", "")).strip()
    color = str(body.get("color", "#6366f1")).strip()
    icon = str(body.get("icon", "folder")).strip()

    if not name:
        return json_error("Folder name is required.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)

        if parent_id is not None:
            parent = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (parent_id, user["id"])).fetchone()
            if not parent:
                return json_error("Parent folder not found.", status_code=404)
            is_subject_root = 0
        else:
            is_subject_root = 1

        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO folders (user_id, parent_id, name, description, color, icon, is_subject_root, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user["id"], parent_id, name, description, color, icon, is_subject_root, ts, ts),
        )
        folder = row_to_dict(conn.execute("SELECT * FROM folders WHERE id = ?", (cur.lastrowid,)).fetchone())
    return json_ok({"folder": folder}, status_code=201)


async def update_folder(request: Request) -> JSONResponse:
    folder_id = int(request.path_params["folder_id"])
    body = await read_json_body(request)
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        folder = row_to_dict(conn.execute("SELECT * FROM folders WHERE id = ? AND user_id = ?", (folder_id, user["id"])).fetchone())
        if not folder:
            return json_error("Folder not found.", status_code=404)

        name = str(body.get("name", folder["name"])).strip() or folder["name"]
        description = str(body.get("description", folder["description"])).strip()
        color = str(body.get("color", folder["color"])).strip()
        icon = str(body.get("icon", folder["icon"])).strip()

        conn.execute(
            "UPDATE folders SET name = ?, description = ?, color = ?, icon = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (name, description, color, icon, now_iso(), folder_id, user["id"]),
        )
        updated = row_to_dict(conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone())
    return json_ok({"folder": updated})


async def delete_folder(request: Request) -> JSONResponse:
    folder_id = int(request.path_params["folder_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        folder = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (folder_id, user["id"])).fetchone()
        if not folder:
            return json_error("Folder not found.", status_code=404)

        # Collect all files inside folder subtree so we can clean up disk storage
        all_folders = conn.execute("SELECT id, parent_id FROM folders WHERE user_id = ?", (user["id"],)).fetchall()
        children: dict[int | None, list[int]] = {}
        for f in all_folders:
            children.setdefault(f["parent_id"], []).append(f["id"])
        subtree = [folder_id]
        q = [folder_id]
        while q:
            curr = q.pop(0)
            for ch in children.get(curr, []):
                subtree.append(ch)
                q.append(ch)

        placeholders = ",".join("?" for _ in subtree)
        docs = conn.execute(
            f"SELECT storage_path FROM documents WHERE user_id = ? AND folder_id IN ({placeholders})",
            tuple([user["id"]] + subtree),
        ).fetchall()
        for d in docs:
            p = Path(d["storage_path"])
            if p.exists():
                p.unlink(missing_ok=True)

        conn.execute("DELETE FROM folders WHERE id = ? AND user_id = ?", (folder_id, user["id"]))
    return json_ok({"ok": True})


async def list_documents(request: Request) -> JSONResponse:
    folder_id = request.query_params.get("folder_id")
    q = request.query_params.get("q", "").strip().lower()
    sort_by = request.query_params.get("sort", "date_desc")

    order_sql = {
        "name_asc": "d.title COLLATE NOCASE ASC",
        "name_desc": "d.title COLLATE NOCASE DESC",
        "date_asc": "d.created_at ASC",
        "date_desc": "d.created_at DESC",
    }.get(sort_by, "d.created_at DESC")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)

        sql = f"""
            SELECT d.*, f.name AS folder_name
            FROM documents d
            JOIN folders f ON f.id = d.folder_id
            WHERE d.user_id = ?
        """
        params: list[Any] = [user["id"]]
        if folder_id:
            sql += " AND d.folder_id = ?"
            params.append(int(folder_id))
        sql += f" ORDER BY {order_sql}"

        rows = rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())

    docs = []
    for r in rows:
        item = _serialize_doc(r)
        item["folder_name"] = r.get("folder_name", "")
        if q:
            haystack = " ".join([
                item["title"].lower(),
                item["original_filename"].lower(),
                item["description"].lower(),
                " ".join(t.lower() for t in item["tags"]),
            ])
            if q not in haystack:
                continue
        docs.append(item)

    return json_ok({"documents": docs})


async def upload_documents(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        user_id = user["id"]

    form = await request.form()
    folder_id_raw = form.get("folder_id")
    if not folder_id_raw:
        return json_error("Please select a subject folder or unit.")
    folder_id = int(str(folder_id_raw))

    tags_raw = str(form.get("tags", "")).strip()
    tags = [t.strip() for t in tags_raw.split(",") if t.strip()] if tags_raw else []
    description = str(form.get("description", "")).strip()

    files = form.getlist("files")
    if not files:
        single = form.get("file")
        if single is not None:
            files = [single]
    if not files:
        return json_error("Please select at least one PDF file to upload.")

    with get_db() as conn:
        folder = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (folder_id, user_id)).fetchone()
        if not folder:
            return json_error("Target folder not found.", status_code=404)

    user_upload_dir = UPLOADS_DIR / str(user_id)
    user_upload_dir.mkdir(parents=True, exist_ok=True)

    uploaded_docs: list[dict[str, Any]] = []
    errors: list[str] = []
    xp_info: dict[str, Any] = {}

    with get_db() as conn:
        for file_item in files:
            orig_name = safe_filename(getattr(file_item, "filename", "document.pdf"))
            raw = await file_item.read()
            ok, msg = validate_pdf_bytes(raw, MAX_PDF_SIZE_BYTES)
            if not ok:
                errors.append(f"{orig_name}: {msg}")
                continue

            stored_name = f"{secrets.token_hex(8)}_{orig_name}"
            if not stored_name.lower().endswith(".pdf"):
                stored_name += ".pdf"
            target_path = ensure_within_dir(user_upload_dir, user_upload_dir / stored_name)
            target_path.write_bytes(raw)

            title = Path(orig_name).stem.replace("_", " ").replace("-", " ").strip() or orig_name
            ts = now_iso()
            cur = conn.execute(
                """
                INSERT INTO documents (user_id, folder_id, title, original_filename, storage_path, file_size, tags_json, description, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, folder_id, title, orig_name, str(target_path), len(raw), json.dumps(tags), description, ts, ts),
            )
            doc_id = cur.lastrowid
            try:
                index_document_in_db(conn, user_id, doc_id, folder_id, target_path)
            except Exception:
                conn.execute(
                    "UPDATE documents SET extracted_text_status = 'extraction_error' WHERE id = ?",
                    (doc_id,),
                )

            doc_row = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone())
            uploaded_docs.append(_serialize_doc(doc_row))
            xp_info = award_xp_and_streak(conn, user_id, "pdf_upload", xp=25, minutes=5, metadata={"document_id": doc_id})

    if not uploaded_docs and errors:
        return json_error("; ".join(errors), status_code=400)

    return json_ok({"documents": uploaded_docs, "errors": errors, "gamification": xp_info}, status_code=201)


async def update_document(request: Request) -> JSONResponse:
    doc_id = int(request.path_params["doc_id"])
    body = await read_json_body(request)
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"])).fetchone())
        if not doc:
            return json_error("Document not found.", status_code=404)

        title = str(body.get("title", doc["title"])).strip() or doc["title"]
        description = str(body.get("description", doc["description"])).strip()
        tags = body.get("tags")
        if isinstance(tags, str):
            tags_list = [t.strip() for t in tags.split(",") if t.strip()]
        elif isinstance(tags, list):
            tags_list = [str(t).strip() for t in tags if str(t).strip()]
        else:
            tags_list = parse_json_field(doc["tags_json"], [])

        folder_id = int(body.get("folder_id", doc["folder_id"]))
        if folder_id != doc["folder_id"]:
            f = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (folder_id, user["id"])).fetchone()
            if not f:
                return json_error("Target folder not found.", status_code=404)
            conn.execute("UPDATE document_chunks SET folder_id = ? WHERE document_id = ? AND user_id = ?", (folder_id, doc_id, user["id"]))

        conn.execute(
            "UPDATE documents SET title = ?, description = ?, tags_json = ?, folder_id = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (title, description, json.dumps(tags_list), folder_id, now_iso(), doc_id, user["id"]),
        )
        updated = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone())
    return json_ok({"document": _serialize_doc(updated)})


async def delete_document(request: Request) -> JSONResponse:
    doc_id = int(request.path_params["doc_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"])).fetchone())
        if not doc:
            return json_error("Document not found.", status_code=404)

        p = Path(doc["storage_path"])
        if p.exists():
            p.unlink(missing_ok=True)
        conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"]))
    return json_ok({"ok": True})


async def serve_document_file(request: Request) -> Any:
    doc_id = int(request.path_params["doc_id"])
    download = request.query_params.get("download") == "1"
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"])).fetchone())
        if not doc:
            return json_error("Document not found.", status_code=404)

    file_path = Path(doc["storage_path"])
    if not file_path.exists():
        return json_error("PDF file is missing on storage.", status_code=404)

    disposition = "attachment" if download else "inline"
    return FileResponse(
        str(file_path),
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{safe_filename(doc["original_filename"])}"'},
    )


async def get_document_extracted_text(request: Request) -> JSONResponse:
    doc_id = int(request.path_params["doc_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"])).fetchone())
        if not doc:
            return json_error("Document not found.", status_code=404)
        chunks = rows_to_dicts(
            conn.execute(
                "SELECT page_number, chunk_index, content FROM document_chunks WHERE document_id = ? AND user_id = ? ORDER BY page_number, chunk_index",
                (doc_id, user["id"]),
            ).fetchall()
        )
    return json_ok({"document": _serialize_doc(doc), "chunks": chunks})


library_routes = [
    Route("/api/library/folders", list_folders, methods=["GET"]),
    Route("/api/library/folders", create_folder, methods=["POST"]),
    Route("/api/library/folders/{folder_id:int}", update_folder, methods=["PUT"]),
    Route("/api/library/folders/{folder_id:int}", delete_folder, methods=["DELETE"]),
    Route("/api/library/documents", list_documents, methods=["GET"]),
    Route("/api/library/documents/upload", upload_documents, methods=["POST"]),
    Route("/api/library/documents/{doc_id:int}", update_document, methods=["PUT"]),
    Route("/api/library/documents/{doc_id:int}", delete_document, methods=["DELETE"]),
    Route("/api/library/documents/{doc_id:int}/file", serve_document_file, methods=["GET"]),
    Route("/api/library/documents/{doc_id:int}/text", get_document_extracted_text, methods=["GET"]),
]

