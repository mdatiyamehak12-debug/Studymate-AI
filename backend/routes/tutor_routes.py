"""Advanced AI Tutor (RAG + 10 Quick Actions + Teach Me This Chapter) and Ask with Image (Vision AI)."""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from backend.ai_service import analyze_image_with_vision, generate_text
from backend.config import MAX_IMAGE_SIZE_BYTES, VISION_DIR
from backend.database import get_db, now_iso, parse_json_field, row_to_dict, rows_to_dicts
from backend.deps import award_xp_and_streak, handle_ai_exception, json_error, json_ok, read_json_body, require_ai_config, require_user
from backend.pdf_service import get_document_full_text, retrieve_relevant_chunks
from backend.security import ensure_within_dir, validate_image_bytes

QUICK_ACTION_INSTRUCTIONS = {
    "explain_simply": "Explain this concept in crystal-clear, simple language suitable for a first-time learner.",
    "explain_detail": "Provide a deep, rigorous university-level explanation covering underlying mechanisms and details.",
    "give_examples": "Provide 3 concrete real-world and laboratory/scientific examples illustrating this concept.",
    "analogy": "Explain this concept using a vivid, memorable real-world analogy and map each part back to the science.",
    "generate_diagram": "Provide a clear structured ASCII/Mermaid/step-flow diagram and component breakdown explaining this topic.",
    "mark_2": "Write a crisp, high-scoring 2-mark university examination answer (3-4 key sentences + definition).",
    "mark_5": "Write a well-structured 5-mark university examination answer with headings, bullet points, and an example.",
    "mark_10": "Write a comprehensive 10-mark university examination essay answer with Introduction, Mechanism/Core Theory, Diagrammatic Flow, Applications, and Conclusion.",
    "test_knowledge": "Ask the student 2 diagnostic questions (one conceptual, one application) without giving away the answers yet, and invite them to reply.",
    "explain_again": "Re-explain the previous topic from a fresh angle using shorter sentences and a step-by-step breakdown.",
}


async def list_tutor_sessions(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        sessions = rows_to_dicts(
            conn.execute(
                """
                SELECT ts.*, COALESCE(f.name, '') AS folder_name, COALESCE(d.title, '') AS document_title
                FROM tutor_sessions ts
                LEFT JOIN folders f ON f.id = ts.folder_id
                LEFT JOIN documents d ON d.id = ts.document_id
                WHERE ts.user_id = ?
                ORDER BY ts.updated_at DESC
                """,
                (user["id"],),
            ).fetchall()
        )
    return json_ok({"sessions": sessions})


async def create_tutor_session(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    folder_id = body.get("folder_id")
    document_id = body.get("document_id")
    mode = str(body.get("mode", "chat"))
    title = str(body.get("title", "AI Tutor Session")).strip() or "AI Tutor Session"

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO tutor_sessions (user_id, folder_id, document_id, title, mode, chapter_state_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, '{}', ?, ?)
            """,
            (user["id"], folder_id, document_id, title, mode, ts, ts),
        )
        session = row_to_dict(conn.execute("SELECT * FROM tutor_sessions WHERE id = ?", (cur.lastrowid,)).fetchone())
    return json_ok({"session": session}, status_code=201)


async def get_tutor_messages(request: Request) -> JSONResponse:
    session_id = int(request.path_params["session_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        session = row_to_dict(conn.execute("SELECT * FROM tutor_sessions WHERE id = ? AND user_id = ?", (session_id, user["id"])).fetchone())
        if not session:
            return json_error("Tutor session not found.", status_code=404)
        msgs = rows_to_dicts(
            conn.execute(
                "SELECT * FROM tutor_messages WHERE session_id = ? AND user_id = ? ORDER BY id ASC",
                (session_id, user["id"]),
            ).fetchall()
        )
    for m in msgs:
        m["citations"] = parse_json_field(m.get("citations_json"), [])
    session["chapter_state"] = parse_json_field(session.get("chapter_state_json"), {})
    return json_ok({"session": session, "messages": msgs})


async def send_tutor_message(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    session_id = body.get("session_id")
    message = str(body.get("message", "")).strip()
    action_type = str(body.get("action_type", "")).strip()
    folder_id = body.get("folder_id")
    document_id = body.get("document_id")

    if not message and not action_type:
        return json_error("Please enter a question or choose a quick action.")

    effective_query = message or QUICK_ACTION_INSTRUCTIONS.get(action_type, "Help me understand this topic.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err

        ts = now_iso()
        if not session_id:
            cur = conn.execute(
                "INSERT INTO tutor_sessions (user_id, folder_id, document_id, title, mode, chapter_state_json, created_at, updated_at) VALUES (?, ?, ?, ?, 'chat', '{}', ?, ?)",
                (user["id"], folder_id, document_id, (message[:50] or action_type), ts, ts),
            )
            session_id = cur.lastrowid
        else:
            session = row_to_dict(conn.execute("SELECT * FROM tutor_sessions WHERE id = ? AND user_id = ?", (int(session_id), user["id"])).fetchone())
            if not session:
                return json_error("Tutor session not found.", status_code=404)
            folder_id = folder_id or session["folder_id"]
            document_id = document_id or session["document_id"]

        history = rows_to_dicts(
            conn.execute(
                "SELECT role, content FROM tutor_messages WHERE session_id = ? AND user_id = ? ORDER BY id DESC LIMIT 8",
                (int(session_id), user["id"]),
            ).fetchall()
        )
        history.reverse()

        chunks = retrieve_relevant_chunks(
            conn,
            user["id"],
            effective_query,
            folder_id=int(folder_id) if folder_id else None,
            document_id=int(document_id) if document_id else None,
            top_k=5,
        )

    rag_block = "\n\n".join(
        f"[Source: {c['document_title']} | Page {c['page_number']}]\n{c['content']}"
        for c in chunks
    )
    history_block = "\n".join(f"{h['role'].upper()}: {h['content']}" for h in history)
    action_note = QUICK_ACTION_INSTRUCTIONS.get(action_type, "")

    prompt = (
        f"Conversation History:\n{history_block or 'None'}\n\n"
        f"Uploaded PDF Excerpts (RAG):\n{rag_block or 'No matching uploaded PDF excerpts found.'}\n\n"
        f"Quick Action Directive: {action_note or 'Standard Tutoring'}\n"
        f"Student Message: {effective_query}\n\n"
        "Respond as an encouraging, expert university professor. "
        "Return valid JSON with keys:\n"
        "- 'answer_markdown': clear structured explanation. Explicitly label sections or statements with **(From Your Uploaded PDFs)** when supported by the provided excerpts (citing document title & page number) and **(Additional General Knowledge)** when supplementing beyond the excerpts.\n"
        "- 'knowledge_source': one of 'document_supported', 'hybrid', or 'general_knowledge'.\n"
        "- 'follow_up_suggestions': list of 2-3 helpful follow-up questions the student could click next."
    )

    try:
        ai_res = await generate_text(
            cfg,
            prompt,
            system_prompt="You are StudyMate AI Tutor, a warm and rigorous university professor using Retrieval-Augmented Generation.",
            expect_json=True,
        )
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    answer_md = str(ai_res.get("answer_markdown") or "")
    knowledge_source = str(ai_res.get("knowledge_source") or ("hybrid" if chunks else "general_knowledge"))
    citations = [
        {"document_id": c["document_id"], "document_title": c["document_title"], "page_number": c["page_number"], "score": c["score"]}
        for c in chunks
    ]

    with get_db() as conn:
        ts = now_iso()
        conn.execute(
            "INSERT INTO tutor_messages (session_id, user_id, role, content, action_type, citations_json, knowledge_source, created_at) VALUES (?, ?, 'user', ?, ?, '[]', 'user', ?)",
            (int(session_id), user["id"], message or f"[{action_type}]", action_type, ts),
        )
        cur = conn.execute(
            "INSERT INTO tutor_messages (session_id, user_id, role, content, action_type, citations_json, knowledge_source, created_at) VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?)",
            (int(session_id), user["id"], answer_md, action_type, json.dumps(citations), knowledge_source, ts),
        )
        conn.execute("UPDATE tutor_sessions SET updated_at = ? WHERE id = ?", (ts, int(session_id)))
        xp = award_xp_and_streak(conn, user["id"], "tutor_chat", xp=15, minutes=5, metadata={"session_id": int(session_id)})
        assistant_msg = row_to_dict(conn.execute("SELECT * FROM tutor_messages WHERE id = ?", (cur.lastrowid,)).fetchone())
        assistant_msg["citations"] = citations

    return json_ok({
        "session_id": int(session_id),
        "assistant_message": assistant_msg,
        "follow_up_suggestions": ai_res.get("follow_up_suggestions", []),
        "gamification": xp,
    })


async def teach_chapter_start(request: Request) -> JSONResponse:
    """TEACH ME THIS CHAPTER: Break PDF into ordered topics and teach Topic 1 with a check question."""
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    if not doc_id:
        return json_error("Please select a PDF chapter/document to start guided teaching.")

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
        "You are running 'TEACH ME THIS CHAPTER' mode. Analyze this document and divide it into 4-6 logical sequential teaching topics. "
        "Then immediately teach Topic 1 clearly, citing page numbers, and end with 1 short comprehension check question for the student to answer before advancing.\n"
        "Return valid JSON:\n"
        "{\n"
        "  'topics': [{'index': 0, 'title': string, 'summary': string}],\n"
        "  'lesson_markdown': string (teaching Topic 1 + comprehension check question at the end),\n"
        "  'check_question': string\n"
        "}\n\n"
        f"Document: {doc['title']}\n\n{text}"
    )
    try:
        res = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    topics = res.get("topics") or []
    chapter_state = {"current_index": 0, "topics": topics, "completed_indices": []}
    lesson_md = str(res.get("lesson_markdown") or "")

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO tutor_sessions (user_id, folder_id, document_id, title, mode, chapter_state_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'teach_chapter', ?, ?, ?)
            """,
            (user["id"], doc["folder_id"], doc["id"], f"Teach Me: {doc['title']}", json.dumps(chapter_state), ts, ts),
        )
        sid = cur.lastrowid
        conn.execute(
            "INSERT INTO tutor_messages (session_id, user_id, role, content, action_type, citations_json, knowledge_source, created_at) VALUES (?, ?, 'assistant', ?, 'teach_chapter_start', '[]', 'document_supported', ?)",
            (sid, user["id"], lesson_md, ts),
        )
        xp = award_xp_and_streak(conn, user["id"], "teach_chapter", xp=20, minutes=10, metadata={"session_id": sid})

    return json_ok({"session_id": sid, "chapter_state": chapter_state, "lesson_markdown": lesson_md, "gamification": xp}, status_code=201)


async def teach_chapter_respond(request: Request) -> JSONResponse:
    """Evaluate student's understanding of the current topic and advance if understood."""
    session_id = int(request.path_params["session_id"])
    body = await read_json_body(request)
    student_reply = str(body.get("message", "")).strip()
    if not student_reply:
        return json_error("Please enter your answer to continue.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        session = row_to_dict(conn.execute("SELECT * FROM tutor_sessions WHERE id = ? AND user_id = ?", (session_id, user["id"])).fetchone())
        if not session:
            return json_error("Session not found.", status_code=404)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err

        state = parse_json_field(session.get("chapter_state_json"), {})
        topics = state.get("topics", [])
        idx = int(state.get("current_index", 0))
        current_topic = topics[idx] if idx < len(topics) else {"title": "Final Review"}
        next_topic = topics[idx + 1] if (idx + 1) < len(topics) else None

        doc_chunks = retrieve_relevant_chunks(
            conn,
            user["id"],
            f"{current_topic.get('title', '')} {next_topic.get('title', '') if next_topic else ''}",
            document_id=session["document_id"],
            top_k=5,
        )
        rag_text = "\n\n".join(f"[Page {c['page_number']}] {c['content']}" for c in doc_chunks)

    prompt = (
        f"Current Topic ({idx + 1}/{max(len(topics), 1)}): {current_topic}\n"
        f"Next Topic: {next_topic or 'Chapter Complete'}\n"
        f"PDF Excerpts:\n{rag_text}\n\n"
        f"Student's Answer: {student_reply}\n\n"
        "Evaluate the student's answer warmly and accurately.\n"
        "- If they show solid understanding ('understood': true), praise/clarify briefly and immediately teach the Next Topic (with a new comprehension check question), or congratulate them if Chapter Complete.\n"
        "- If they have a misconception ('understood': false), gently explain the gap with an analogy/example and ask them to try one quick follow-up question on the SAME topic.\n"
        "Return JSON: {'understood': boolean, 'reply_markdown': string}"
    )

    try:
        res = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    understood = bool(res.get("understood", True))
    reply_md = str(res.get("reply_markdown") or "")
    if understood:
        completed = state.get("completed_indices", [])
        if idx not in completed:
            completed.append(idx)
        state["completed_indices"] = completed
        if idx + 1 < len(topics):
            state["current_index"] = idx + 1

    with get_db() as conn:
        ts = now_iso()
        conn.execute(
            "INSERT INTO tutor_messages (session_id, user_id, role, content, action_type, citations_json, knowledge_source, created_at) VALUES (?, ?, 'user', ?, 'teach_chapter_reply', '[]', 'user', ?)",
            (session_id, user["id"], student_reply, ts),
        )
        conn.execute(
            "INSERT INTO tutor_messages (session_id, user_id, role, content, action_type, citations_json, knowledge_source, created_at) VALUES (?, ?, 'assistant', ?, 'teach_chapter_eval', '[]', 'document_supported', ?)",
            (session_id, user["id"], reply_md, ts),
        )
        conn.execute(
            "UPDATE tutor_sessions SET chapter_state_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(state), ts, session_id),
        )
        xp = award_xp_and_streak(conn, user["id"], "teach_chapter_step", xp=20 if understood else 10, minutes=5)

    return json_ok({"understood": understood, "chapter_state": state, "reply_markdown": reply_md, "gamification": xp})


async def ask_with_image(request: Request) -> JSONResponse:
    """ASK WITH IMAGE: Vision AI analyzes diagram/screenshot/notes + links to relevant PDFs via RAG."""
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err
        user_id = user["id"]

    form = await request.form()
    file = form.get("file")
    prompt = str(form.get("prompt", "Explain every component in this image step by step.")).strip()
    folder_id_raw = form.get("folder_id")
    folder_id = int(str(folder_id_raw)) if folder_id_raw else None

    if file is None:
        return json_error("Please upload an image (screenshot, diagram, or handwritten notes).")

    raw = await file.read()
    ok, msg, mime = validate_image_bytes(raw, MAX_IMAGE_SIZE_BYTES)
    if not ok:
        return json_error(msg)

    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}[mime]
    user_dir = VISION_DIR / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    fname = f"vision_{secrets.token_hex(8)}{ext}"
    target = ensure_within_dir(user_dir, user_dir / fname)
    target.write_bytes(raw)

    with get_db() as conn:
        chunks = retrieve_relevant_chunks(conn, user_id, prompt, folder_id=folder_id, top_k=4)
    rag_context = "\n\n".join(f"[{c['document_title']} p.{c['page_number']}] {c['content']}" for c in chunks)

    try:
        vision_res = await analyze_image_with_vision(cfg, raw, mime, prompt, rag_context)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user_id)

    extracted_text = str(vision_res.get("extracted_text") or "")
    components = vision_res.get("identified_components") or []
    step_md = str(vision_res.get("step_by_step_explanation") or "")
    simplified = str(vision_res.get("simplified_summary") or "")
    pdf_conn = str(vision_res.get("pdf_connections") or "")

    full_md = f"### Step-by-Step Analysis\n{step_md}\n\n"
    if components:
        full_md += "### Identified Components\n" + "\n".join(
            f"- **{c.get('name', 'Component')}**: {c.get('role', '')}" for c in components
        ) + "\n\n"
    if simplified:
        full_md += f"### Key Takeaway\n{simplified}\n\n"
    if pdf_conn:
        full_md += f"### Connection to Your Uploaded PDFs\n{pdf_conn}\n"

    citations = [
        {"document_id": c["document_id"], "document_title": c["document_title"], "page_number": c["page_number"]}
        for c in chunks
    ]

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO vision_queries (user_id, folder_id, image_path, prompt, extracted_text, analysis_markdown, related_citations_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, folder_id, f"/api/vision/image/{user_id}/{fname}", prompt, extracted_text, full_md, json.dumps(citations), ts),
        )
        xp = award_xp_and_streak(conn, user_id, "vision_query", xp=25, minutes=5, metadata={"vision_id": cur.lastrowid})

    return json_ok({
        "vision_id": cur.lastrowid,
        "image_url": f"/api/vision/image/{user_id}/{fname}",
        "extracted_text": extracted_text,
        "components": components,
        "analysis_markdown": full_md,
        "citations": citations,
        "gamification": xp,
    }, status_code=201)


async def list_vision_history(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        rows = rows_to_dicts(
            conn.execute("SELECT * FROM vision_queries WHERE user_id = ? ORDER BY id DESC LIMIT 20", (user["id"],)).fetchall()
        )
    for r in rows:
        r["citations"] = parse_json_field(r.get("related_citations_json"), [])
    return json_ok({"history": rows})


async def serve_vision_image(request: Request) -> Any:
    user_id = int(request.path_params["user_id"])
    filename = Path(request.path_params["filename"]).name
    with get_db() as conn:
        user = require_user(request, conn)
        if not user or user["id"] != user_id:
            return json_error("Forbidden.", status_code=403)
    target = ensure_within_dir(VISION_DIR / str(user_id), VISION_DIR / str(user_id) / filename)
    if not target.exists():
        return json_error("Image not found.", status_code=404)
    return FileResponse(str(target))


tutor_routes = [
    Route("/api/tutor/sessions", list_tutor_sessions, methods=["GET"]),
    Route("/api/tutor/sessions", create_tutor_session, methods=["POST"]),
    Route("/api/tutor/sessions/{session_id:int}/messages", get_tutor_messages, methods=["GET"]),
    Route("/api/tutor/chat", send_tutor_message, methods=["POST"]),
    Route("/api/tutor/teach-chapter/start", teach_chapter_start, methods=["POST"]),
    Route("/api/tutor/teach-chapter/{session_id:int}/respond", teach_chapter_respond, methods=["POST"]),
    Route("/api/vision/analyze", ask_with_image, methods=["POST"]),
    Route("/api/vision/history", list_vision_history, methods=["GET"]),
    Route("/api/vision/image/{user_id:int}/{filename:str}", serve_vision_image, methods=["GET"]),
]

