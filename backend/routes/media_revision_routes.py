"""Phase 4 routes: AI Study Videos, Audio Learning (TTS), Revision Centre, and Exam Preparation."""

from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from backend.ai_service import generate_text, submit_external_video_job, synthesize_speech_file
from backend.config import AUDIO_DIR
from backend.database import get_db, now_iso, parse_json_field, row_to_dict, rows_to_dicts
from backend.deps import award_xp_and_streak, handle_ai_exception, json_error, json_ok, read_json_body, require_ai_config, require_user
from backend.pdf_service import get_document_full_text
from backend.security import ensure_within_dir


def _format_vtt_time(seconds: int) -> str:
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hrs:02d}:{mins:02d}:{secs:02d}.000"


def _build_vtt(scenes: list[dict[str, Any]], total_minutes: int) -> str:
    if not scenes:
        return "WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nStudyMate AI Video\n"
    total_sec = total_minutes * 60
    per_scene = max(15, total_sec // len(scenes))
    lines = ["WEBVTT", ""]
    cursor = 0
    for idx, sc in enumerate(scenes, start=1):
        start_t = _format_vtt_time(cursor)
        end_t = _format_vtt_time(cursor + per_scene)
        narration = str(sc.get("narration", "")).strip()
        lines.append(f"{idx}")
        lines.append(f"{start_t} --> {end_t}")
        lines.append(narration)
        lines.append("")
        cursor += per_scene
    return "\n".join(lines)


# ---- AI STUDY VIDEOS ----

async def list_study_videos(request: Request) -> JSONResponse:
    folder_id = request.query_params.get("folder_id")
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        sql = """
            SELECT v.*, f.name AS folder_name
            FROM study_videos v
            JOIN folders f ON f.id = v.folder_id
            WHERE v.user_id = ?
        """
        params: list[Any] = [user["id"]]
        if folder_id:
            sql += " AND v.folder_id = ?"
            params.append(int(folder_id))
        sql += " ORDER BY v.id DESC"
        rows = rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())
    for r in rows:
        r["script"] = parse_json_field(r.get("script_json"), {})
    return json_ok({"videos": rows})


async def generate_study_video(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    duration = int(body.get("duration_minutes", 5))
    if duration not in (2, 5, 10):
        duration = 5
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

    scene_count = {2: 4, 5: 6, 10: 9}[duration]
    prompt = (
        f"Create a {duration}-minute educational video script with {scene_count} scenes from this study PDF. "
        "Return valid JSON:\n"
        "{\n"
        "  'title': string,\n"
        "  'learning_objective': string,\n"
        "  'scenes': [\n"
        "    {'scene_number': 1, 'heading': string, 'narration': string, 'visual_prompt': string, 'key_bullets': [strings], 'diagram_hint': 'flow'|'cycle'|'comparison'|'hierarchy'}\n"
        "  ]\n"
        "}\n\n"
        f"Document: {doc['title']}\n\n{text}"
    )
    try:
        script = await generate_text(cfg, prompt, expect_json=True)
        scenes = script.get("scenes") or []
        ext_job = await submit_external_video_job(cfg, str(script.get("title") or doc["title"]), duration, scenes)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    title = str(script.get("title") or f"{doc['title']} ({duration}-Min Study Video)")
    vtt = _build_vtt(scenes, duration)

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO study_videos (user_id, folder_id, document_id, title, duration_minutes, script_json, subtitles_vtt, external_job_id, external_video_url, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"], doc["folder_id"], doc["id"], title, duration,
                json.dumps(script), vtt, ext_job.get("job_id", ""), ext_job.get("video_url", ""),
                ext_job.get("status", "ready"), ts,
            ),
        )
        row = row_to_dict(conn.execute("SELECT * FROM study_videos WHERE id = ?", (cur.lastrowid,)).fetchone())
        row["script"] = script
        xp = award_xp_and_streak(conn, user["id"], "video_generated", xp=30, minutes=duration)

    return json_ok({"video": row, "external_service": ext_job, "gamification": xp}, status_code=201)


# ---- AUDIO LEARNING ----

async def list_audio_notes(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT a.*, f.name AS folder_name
                FROM audio_notes a
                JOIN folders f ON f.id = a.folder_id
                WHERE a.user_id = ?
                ORDER BY a.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )
    for r in rows:
        r["audio_url"] = f"/api/audio/{r['id']}/file" if r["audio_path"] else ""
    return json_ok({"audio_notes": rows})


async def create_audio_note(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    folder_id = body.get("folder_id")
    note_id = body.get("note_id")
    title = str(body.get("title", "")).strip()
    source_text = str(body.get("source_text", "")).strip()
    voice = str(body.get("voice", "alloy")).strip()

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        if note_id:
            note = row_to_dict(conn.execute("SELECT * FROM notes WHERE id = ? AND user_id = ?", (int(note_id), user["id"])).fetchone())
            if not note:
                return json_error("Note not found.", status_code=404)
            folder_id = folder_id or note["folder_id"]
            title = title or f"Audio: {note['title']}"
            source_text = source_text or note["content_markdown"]
        if not folder_id or not source_text:
            return json_error("Please select a note/folder and provide text for audio conversion.")

        from backend.ai_service import get_effective_ai_config
        cfg = get_effective_ai_config(conn, user["id"])
        user_id = user["id"]

    audio_rel_path = ""
    engine = "browser"
    if cfg["server_tts_configured"]:
        user_dir = AUDIO_DIR / str(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        fname = f"audio_{secrets.token_hex(8)}.mp3"
        target = ensure_within_dir(user_dir, user_dir / fname)
        try:
            ok, engine = await synthesize_speech_file(cfg, source_text, target, voice=voice)
            if ok:
                audio_rel_path = str(target)
        except Exception as exc:
            with get_db() as conn:
                return handle_ai_exception(exc, conn, user_id)

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            "INSERT INTO audio_notes (user_id, folder_id, note_id, title, source_text, audio_path, tts_engine, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, int(folder_id), note_id, title or "Audio Study Note", source_text, audio_rel_path, engine, ts),
        )
        row = row_to_dict(conn.execute("SELECT * FROM audio_notes WHERE id = ?", (cur.lastrowid,)).fetchone())
        row["audio_url"] = f"/api/audio/{row['id']}/file" if row["audio_path"] else ""
        xp = award_xp_and_streak(conn, user_id, "audio_note_created", xp=15, minutes=5)

    return json_ok({"audio_note": row, "gamification": xp}, status_code=201)


async def serve_audio_file(request: Request) -> Any:
    audio_id = int(request.path_params["audio_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        row = row_to_dict(conn.execute("SELECT * FROM audio_notes WHERE id = ? AND user_id = ?", (audio_id, user["id"])).fetchone())
        if not row or not row["audio_path"]:
            return json_error("Audio file not found.", status_code=404)
    p = Path(row["audio_path"])
    if not p.exists():
        return json_error("Audio file missing.", status_code=404)
    return FileResponse(str(p), media_type="audio/mpeg")


# ---- REVISION CENTRE ----

async def get_revision_summary(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        now = now_iso()
        due_cards = rows_to_dicts(
            conn.execute(
                """
                SELECT c.*, d.title AS deck_title, f.name AS folder_name
                FROM flashcards c
                JOIN flashcard_decks d ON d.id = c.deck_id
                JOIN folders f ON f.id = d.folder_id
                WHERE c.user_id = ? AND c.next_review_at <= ?
                ORDER BY c.next_review_at ASC LIMIT 40
                """,
                (user["id"], now),
            ).fetchall()
        )
        forgotten_cards = rows_to_dicts(
            conn.execute(
                """
                SELECT c.*, d.title AS deck_title
                FROM flashcards c
                JOIN flashcard_decks d ON d.id = c.deck_id
                WHERE c.user_id = ? AND c.mistake_count > 0
                ORDER BY c.mistake_count DESC LIMIT 20
                """,
                (user["id"],),
            ).fetchall()
        )
        attempts = rows_to_dicts(
            conn.execute("SELECT weak_topics_json FROM quiz_attempts WHERE user_id = ? ORDER BY id DESC LIMIT 20", (user["id"],)).fetchall()
        )
        today_prefix = datetime.now(timezone.utc).date().isoformat()
        today_logs = conn.execute(
            "SELECT COALESCE(SUM(minutes), 0) AS mins FROM study_logs WHERE user_id = ? AND created_at LIKE ?",
            (user["id"], f"{today_prefix}%"),
        ).fetchone()["mins"]

    topic_counts: dict[str, int] = {}
    for a in attempts:
        for t in parse_json_field(a["weak_topics_json"], []):
            topic_counts[t] = topic_counts.get(t, 0) + 1
    weak_topics = sorted(
        [{"topic": k, "mistake_frequency": v} for k, v in topic_counts.items()],
        key=lambda x: x["mistake_frequency"],
        reverse=True,
    )

    return json_ok({
        "due_cards": due_cards,
        "forgotten_cards": forgotten_cards,
        "weak_topics": weak_topics,
        "today_minutes": int(today_logs or 0),
        "daily_goal_minutes": int(user.get("daily_goal_minutes", 60)),
    })


# ---- EXAM PREPARATION ----

def _build_study_timetable(exam_date_str: str, chapters: list[str]) -> list[dict[str, Any]]:
    try:
        exam_dt = date.fromisoformat(exam_date_str)
    except ValueError:
        exam_dt = date.today() + timedelta(days=14)
    today = date.today()
    days_left = max(1, (exam_dt - today).days)
    items = chapters or ["Core Concepts Review", "Practice Questions & Flashcards", "Full Mock Examination"]
    schedule: list[dict[str, Any]] = []
    for i, ch in enumerate(items):
        day_offset = min(days_left - 1, int((i / max(len(items), 1)) * days_left))
        target_day = today + timedelta(days=day_offset)
        schedule.append({
            "date": target_day.isoformat(),
            "chapter": ch,
            "task": "Study Smart Notes + Complete Quiz & Due Flashcards",
            "completed": False,
        })
    return schedule


async def list_exams(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        rows = rows_to_dicts(
            conn.execute(
                "SELECT e.*, f.name AS folder_name FROM exams e JOIN folders f ON f.id = e.folder_id WHERE e.user_id = ? ORDER BY e.exam_date ASC",
                (user["id"],),
            ).fetchall()
        )
    for r in rows:
        r["syllabus_chapters"] = parse_json_field(r.get("syllabus_chapters_json"), [])
        r["timetable"] = parse_json_field(r.get("timetable_json"), [])
        r["predicted_questions"] = parse_json_field(r.get("predicted_questions_json"), [])
    return json_ok({"exams": rows})


async def create_exam(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    folder_id = body.get("folder_id")
    title = str(body.get("title", "")).strip()
    exam_date = str(body.get("exam_date", "")).strip()
    chapters_raw = body.get("chapters", [])
    if isinstance(chapters_raw, str):
        chapters = [{"name": c.strip(), "completed": False} for c in chapters_raw.split(",") if c.strip()]
    else:
        chapters = [{"name": str(c.get("name", c) if isinstance(c, dict) else c), "completed": False} for c in chapters_raw]

    if not folder_id or not title or not exam_date:
        return json_error("Subject folder, exam title, and exam date are required.")

    timetable = _build_study_timetable(exam_date, [c["name"] for c in chapters])

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        folder = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (int(folder_id), user["id"])).fetchone()
        if not folder:
            return json_error("Folder not found.", status_code=404)
        cur = conn.execute(
            """
            INSERT INTO exams (user_id, folder_id, title, exam_date, syllabus_chapters_json, timetable_json, predicted_questions_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, '[]', ?)
            """,
            (user["id"], int(folder_id), title, exam_date, json.dumps(chapters), json.dumps(timetable), now_iso()),
        )
        exam = row_to_dict(conn.execute("SELECT * FROM exams WHERE id = ?", (cur.lastrowid,)).fetchone())
        exam["syllabus_chapters"] = chapters
        exam["timetable"] = timetable
        exam["predicted_questions"] = []
    return json_ok({"exam": exam}, status_code=201)


async def generate_exam_predictions(request: Request) -> JSONResponse:
    """Generate clearly labeled AI-predicted important exam questions with 2/5/10-mark answers."""
    exam_id = int(request.path_params["exam_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        exam = row_to_dict(conn.execute("SELECT * FROM exams WHERE id = ? AND user_id = ?", (exam_id, user["id"])).fetchone())
        if not exam:
            return json_error("Exam not found.", status_code=404)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err
        chunks = rows_to_dicts(
            conn.execute(
                "SELECT page_number, content FROM document_chunks WHERE user_id = ? AND folder_id = ? LIMIT 18",
                (user["id"], exam["folder_id"]),
            ).fetchall()
        )
        context = "\n".join(f"[p.{c['page_number']}] {c['content']}" for c in chunks)

    chapters = parse_json_field(exam["syllabus_chapters_json"], [])
    prompt = (
        f"Generate AI-predicted important examination questions and model answers for '{exam['title']}'. "
        "Include 2-mark, 5-mark, and 10-mark questions based on the syllabus and uploaded notes. "
        "Return valid JSON: {'questions': [{'marks': 2|5|10, 'question': string, 'model_answer': string, 'is_ai_prediction': true}]}.\n\n"
        f"Syllabus Chapters: {chapters}\n\nUploaded Subject Excerpts:\n{context or 'General subject syllabus.'}"
    )
    try:
        res = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    questions = res.get("questions") or []
    for q in questions:
        q["is_ai_prediction"] = True
        q["disclaimer"] = "AI-generated study prediction — not a guaranteed examination question."

    with get_db() as conn:
        conn.execute("UPDATE exams SET predicted_questions_json = ? WHERE id = ?", (json.dumps(questions), exam_id))
        xp = award_xp_and_streak(conn, user["id"], "exam_prep", xp=20, minutes=5)

    return json_ok({"predicted_questions": questions, "gamification": xp})


async def toggle_exam_chapter(request: Request) -> JSONResponse:
    exam_id = int(request.path_params["exam_id"])
    body = await read_json_body(request)
    idx = int(body.get("index", -1))
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        exam = row_to_dict(conn.execute("SELECT * FROM exams WHERE id = ? AND user_id = ?", (exam_id, user["id"])).fetchone())
        if not exam:
            return json_error("Exam not found.", status_code=404)
        chapters = parse_json_field(exam["syllabus_chapters_json"], [])
        if 0 <= idx < len(chapters):
            chapters[idx]["completed"] = not bool(chapters[idx].get("completed"))
        conn.execute("UPDATE exams SET syllabus_chapters_json = ? WHERE id = ?", (json.dumps(chapters), exam_id))
    return json_ok({"syllabus_chapters": chapters})


media_revision_routes = [
    Route("/api/videos", list_study_videos, methods=["GET"]),
    Route("/api/videos/generate", generate_study_video, methods=["POST"]),
    Route("/api/audio", list_audio_notes, methods=["GET"]),
    Route("/api/audio", create_audio_note, methods=["POST"]),
    Route("/api/audio/{audio_id:int}/file", serve_audio_file, methods=["GET"]),
    Route("/api/revision/summary", get_revision_summary, methods=["GET"]),
    Route("/api/exams", list_exams, methods=["GET"]),
    Route("/api/exams", create_exam, methods=["POST"]),
    Route("/api/exams/{exam_id:int}/predictions", generate_exam_predictions, methods=["POST"]),
    Route("/api/exams/{exam_id:int}/chapter-toggle", toggle_exam_chapter, methods=["PUT"]),
]
