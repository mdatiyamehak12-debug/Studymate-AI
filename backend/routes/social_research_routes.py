"""Phase 5 routes: Research Explorer, Study Together, Gamification, Study Room & Dashboard summary."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.ai_service import generate_text
from backend.database import get_db, now_iso, parse_json_field, row_to_dict, rows_to_dicts
from backend.deps import BADGE_DEFINITIONS, award_xp_and_streak, handle_ai_exception, json_error, json_ok, read_json_body, require_ai_config, require_user
from backend.research_service import search_academic_papers


# ---- DASHBOARD & GAMIFICATION ----

async def get_dashboard_summary(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        uid = user["id"]

        total_subjects = conn.execute("SELECT COUNT(*) FROM folders WHERE user_id = ? AND parent_id IS NULL", (uid,)).fetchone()[0]
        total_pdfs = conn.execute("SELECT COUNT(*) FROM documents WHERE user_id = ?", (uid,)).fetchone()[0]
        total_notes = conn.execute("SELECT COUNT(*) FROM notes WHERE user_id = ?", (uid,)).fetchone()[0]
        total_flashcards = conn.execute("SELECT COUNT(*) FROM flashcards WHERE user_id = ?", (uid,)).fetchone()[0]
        completed_quizzes = conn.execute("SELECT COUNT(*) FROM quiz_attempts WHERE user_id = ?", (uid,)).fetchone()[0]
        due_flashcards = conn.execute("SELECT COUNT(*) FROM flashcards WHERE user_id = ? AND next_review_at <= ?", (uid, now_iso())).fetchone()[0]

        recent_docs = rows_to_dicts(
            conn.execute(
                "SELECT d.id, d.title, d.original_filename, d.page_count, d.created_at, f.name AS folder_name FROM documents d JOIN folders f ON f.id = d.folder_id WHERE d.user_id = ? ORDER BY d.created_at DESC LIMIT 5",
                (uid,),
            ).fetchall()
        )
        upcoming_exams = rows_to_dicts(
            conn.execute(
                "SELECT e.id, e.title, e.exam_date, f.name AS folder_name FROM exams e JOIN folders f ON f.id = e.folder_id WHERE e.user_id = ? ORDER BY e.exam_date ASC LIMIT 4",
                (uid,),
            ).fetchall()
        )

        # Weekly study progress chart (last 7 days)
        today = datetime.now(timezone.utc).date()
        weekly_chart = []
        for offset in range(6, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            row = conn.execute(
                "SELECT COALESCE(SUM(minutes), 0) AS minutes, COALESCE(SUM(xp_earned), 0) AS xp FROM study_logs WHERE user_id = ? AND created_at LIKE ?",
                (uid, f"{day}%"),
            ).fetchone()
            weekly_chart.append({"date": day, "minutes": int(row["minutes"] or 0), "xp": int(row["xp"] or 0)})

        today_minutes = weekly_chart[-1]["minutes"]
        badges = rows_to_dicts(conn.execute("SELECT * FROM user_badges WHERE user_id = ? ORDER BY unlocked_at DESC", (uid,)).fetchall())

    recommendations = []
    if total_pdfs == 0:
        recommendations.append({"title": "Upload your first study PDF", "action": "library", "detail": "Organize PDFs by subject & unlock Transform My PDF."})
    if due_flashcards > 0:
        recommendations.append({"title": f"Review {due_flashcards} due flashcards", "action": "revision", "detail": "Keep your spaced repetition memory curve sharp."})
    if total_pdfs > 0 and total_notes == 0:
        recommendations.append({"title": "Generate Smart Notes from a PDF", "action": "studio", "detail": "Transform lengthy chapters into exam-ready summaries."})
    if upcoming_exams:
        recommendations.append({"title": f"Prepare for {upcoming_exams[0]['title']}", "action": "revision", "detail": f"Exam on {upcoming_exams[0]['exam_date']}."})

    return json_ok({
        "stats": {
            "total_subjects": total_subjects,
            "total_pdfs": total_pdfs,
            "total_notes": total_notes,
            "total_flashcards": total_flashcards,
            "completed_quizzes": completed_quizzes,
            "due_flashcards": due_flashcards,
            "today_minutes": today_minutes,
            "daily_goal_minutes": int(user.get("daily_goal_minutes", 60)),
            "xp": int(user.get("xp", 0)),
            "level": int(user.get("level", 1)),
            "streak_days": int(user.get("streak_days", 0)),
        },
        "weekly_chart": weekly_chart,
        "recent_documents": recent_docs,
        "upcoming_exams": upcoming_exams,
        "recommendations": recommendations,
        "badges": badges,
    })


async def get_gamification_summary(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        uid = user["id"]
        unlocked = {
            r["badge_code"]: r
            for r in rows_to_dicts(conn.execute("SELECT * FROM user_badges WHERE user_id = ?", (uid,)).fetchall())
        }
        all_badges = [
            {
                "badge_code": code,
                "title": title,
                "description": desc,
                "unlocked": code in unlocked,
                "unlocked_at": unlocked[code]["unlocked_at"] if code in unlocked else None,
            }
            for code, title, desc in BADGE_DEFINITIONS
        ]
        subjects = rows_to_dicts(
            conn.execute(
                """
                SELECT f.id, f.name, f.color,
                    (SELECT COUNT(*) FROM documents d WHERE d.folder_id = f.id) AS docs,
                    (SELECT COUNT(*) FROM notes n WHERE n.folder_id = f.id) AS notes,
                    (SELECT COUNT(*) FROM quizzes q WHERE q.folder_id = f.id) AS quizzes
                FROM folders f
                WHERE f.user_id = ? AND f.parent_id IS NULL
                """,
                (uid,),
            ).fetchall()
        )
        week_logs = conn.execute(
            "SELECT COUNT(*) AS sessions, COALESCE(SUM(minutes), 0) AS minutes FROM study_logs WHERE user_id = ? AND created_at >= ?",
            (uid, (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()),
        ).fetchone()

    weekly_challenges = [
        {"title": "Complete 120 study minutes this week", "current": int(week_logs["minutes"] or 0), "target": 120},
        {"title": "Finish 10 study sessions", "current": int(week_logs["sessions"] or 0), "target": 10},
        {"title": "Reach a 3-day study streak", "current": int(user.get("streak_days", 0)), "target": 3},
    ]

    return json_ok({
        "xp": int(user.get("xp", 0)),
        "level": int(user.get("level", 1)),
        "next_level_xp": int(user.get("level", 1)) * 200,
        "streak_days": int(user.get("streak_days", 0)),
        "badges": all_badges,
        "subjects": subjects,
        "weekly_challenges": weekly_challenges,
    })


async def log_study_room_session(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    minutes = max(1, min(int(body.get("minutes", 25)), 180))
    room_theme = str(body.get("room_theme", ""))
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        xp = award_xp_and_streak(conn, user["id"], "pomodoro_session", xp=max(15, minutes * 2), minutes=minutes, metadata={"room": room_theme})
    return json_ok({"gamification": xp})


# ---- RESEARCH PAPER EXPLORER ----

async def search_papers_route(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
    q = request.query_params.get("q", "").strip()
    source = request.query_params.get("source", "openalex").strip().lower()
    if not q:
        return json_error("Please enter a search query.")
    try:
        papers = await search_academic_papers(q, source=source, limit=8)
    except Exception as exc:
        return json_error(f"Could not query {source} academic API: {exc}", status_code=502)
    return json_ok({"papers": papers})


async def list_saved_papers(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        rows = rows_to_dicts(
            conn.execute(
                "SELECT p.*, COALESCE(f.name, 'Research') AS folder_name FROM research_papers p LEFT JOIN folders f ON f.id = p.folder_id WHERE p.user_id = ? ORDER BY p.id DESC",
                (user["id"],),
            ).fetchall()
        )
    for r in rows:
        r["authors"] = parse_json_field(r.get("authors_json"), [])
        r["analysis"] = parse_json_field(r.get("analysis_json"), {})
    return json_ok({"papers": rows})


async def save_research_paper(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    title = str(body.get("title", "")).strip()
    if not title:
        return json_error("Paper title is required.")
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        cur = conn.execute(
            """
            INSERT INTO research_papers (user_id, folder_id, external_id, source, title, authors_json, year, abstract, url, pdf_url, analysis_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?)
            """,
            (
                user["id"], body.get("folder_id"), str(body.get("external_id", "")), str(body.get("source", "openalex")),
                title, json.dumps(body.get("authors", [])), int(body.get("year") or 0),
                str(body.get("abstract", "")), str(body.get("url", "")), str(body.get("pdf_url", "")), now_iso(),
            ),
        )
        row = row_to_dict(conn.execute("SELECT * FROM research_papers WHERE id = ?", (cur.lastrowid,)).fetchone())
        row["authors"] = parse_json_field(row["authors_json"], [])
        row["analysis"] = {}
    return json_ok({"paper": row}, status_code=201)


async def analyze_research_paper(request: Request) -> JSONResponse:
    paper_id = int(request.path_params["paper_id"])
    body = await read_json_body(request)
    question = str(body.get("question", "")).strip()
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        paper = row_to_dict(conn.execute("SELECT * FROM research_papers WHERE id = ? AND user_id = ?", (paper_id, user["id"])).fetchone())
        if not paper:
            return json_error("Research paper not found.", status_code=404)
        cfg, err = require_ai_config(conn, user["id"])
        if err:
            return err

    prompt = (
        "Analyze this academic research paper for a university student.\n"
        "Return valid JSON with keys: 'summary', 'methodology', 'key_findings' (list), 'limitations' (list), 'answer_to_question'.\n\n"
        f"Title: {paper['title']}\nYear: {paper['year']}\nAbstract: {paper['abstract']}\n"
        f"Specific Question: {question or 'Provide a complete academic breakdown.'}"
    )
    try:
        analysis = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    with get_db() as conn:
        conn.execute("UPDATE research_papers SET analysis_json = ? WHERE id = ?", (json.dumps(analysis), paper_id))
        xp = award_xp_and_streak(conn, user["id"], "research_analysis", xp=20, minutes=5)
    return json_ok({"analysis": analysis, "gamification": xp})


# ---- STUDY TOGETHER ----

async def list_shared_spaces(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        spaces = rows_to_dicts(
            conn.execute(
                """
                SELECT s.*, COALESCE(f.name, '') AS folder_name, COALESCE(n.title, '') AS note_title
                FROM shared_spaces s
                LEFT JOIN folders f ON f.id = s.folder_id
                LEFT JOIN notes n ON n.id = s.note_id
                WHERE s.owner_id = ?
                ORDER BY s.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )
        challenges = rows_to_dicts(
            conn.execute(
                """
                SELECT c.*, q.title AS quiz_title
                FROM quiz_challenges c
                JOIN quizzes q ON q.id = c.quiz_id
                WHERE c.creator_id = ?
                ORDER BY c.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )
    for s in spaces:
        s["messages"] = parse_json_field(s.get("messages_json"), [])
    for c in challenges:
        c["leaderboard"] = parse_json_field(c.get("leaderboard_json"), [])
    return json_ok({"spaces": spaces, "challenges": challenges})


async def create_shared_space(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    title = str(body.get("title", "")).strip()
    folder_id = body.get("folder_id")
    note_id = body.get("note_id")
    permission = str(body.get("permission", "view")).lower()
    if permission not in ("view", "collaborate"):
        permission = "view"
    if not title:
        return json_error("Space title is required.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        token = secrets.token_urlsafe(10)
        cur = conn.execute(
            "INSERT INTO shared_spaces (owner_id, folder_id, note_id, share_token, title, permission, messages_json, created_at) VALUES (?, ?, ?, ?, ?, ?, '[]', ?)",
            (user["id"], folder_id, note_id, token, title, permission, now_iso()),
        )
        space = row_to_dict(conn.execute("SELECT * FROM shared_spaces WHERE id = ?", (cur.lastrowid,)).fetchone())
        space["messages"] = []
    return json_ok({"space": space}, status_code=201)


async def join_shared_space(request: Request) -> JSONResponse:
    token = request.path_params["share_token"]
    with get_db() as conn:
        space = row_to_dict(
            conn.execute(
                """
                SELECT s.*, u.full_name AS owner_name, COALESCE(f.name, '') AS folder_name,
                       COALESCE(n.title, '') AS note_title, COALESCE(n.content_markdown, '') AS note_content
                FROM shared_spaces s
                JOIN users u ON u.id = s.owner_id
                LEFT JOIN folders f ON f.id = s.folder_id
                LEFT JOIN notes n ON n.id = s.note_id
                WHERE s.share_token = ?
                """,
                (token,),
            ).fetchone()
        )
        if not space:
            return json_error("Shared study space not found.", status_code=404)
        folder_notes = []
        if space["folder_id"]:
            folder_notes = rows_to_dicts(
                conn.execute("SELECT id, title, note_type, content_markdown FROM notes WHERE folder_id = ? LIMIT 20", (space["folder_id"],)).fetchall()
            )
    space["messages"] = parse_json_field(space.get("messages_json"), [])
    space["folder_notes"] = folder_notes
    return json_ok({"space": space})


async def post_space_message(request: Request) -> JSONResponse:
    token = request.path_params["share_token"]
    body = await read_json_body(request)
    text = str(body.get("message", "")).strip()
    author = str(body.get("author", "")).strip()
    if not text:
        return json_error("Message cannot be empty.")

    with get_db() as conn:
        user = require_user(request, conn)
        space = row_to_dict(conn.execute("SELECT * FROM shared_spaces WHERE share_token = ?", (token,)).fetchone())
        if not space:
            return json_error("Shared space not found.", status_code=404)
        if space["permission"] != "collaborate" and (not user or user["id"] != space["owner_id"]):
            return json_error("This shared space is view-only.", status_code=403)
        msgs = parse_json_field(space["messages_json"], [])
        msgs.append({
            "author": author or (user["full_name"] if user else "Guest Student"),
            "message": text,
            "created_at": now_iso(),
        })
        conn.execute("UPDATE shared_spaces SET messages_json = ? WHERE id = ?", (json.dumps(msgs), space["id"]))
    return json_ok({"messages": msgs})


async def create_quiz_challenge(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    quiz_id = body.get("quiz_id")
    title = str(body.get("title", "")).strip()
    if not quiz_id:
        return json_error("Please select a quiz.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        quiz = row_to_dict(conn.execute("SELECT * FROM quizzes WHERE id = ? AND user_id = ?", (int(quiz_id), user["id"])).fetchone())
        if not quiz:
            return json_error("Quiz not found.", status_code=404)
        code = f"QUIZ-{secrets.token_hex(3).upper()}"
        cur = conn.execute(
            "INSERT INTO quiz_challenges (creator_id, quiz_id, challenge_code, title, leaderboard_json, created_at) VALUES (?, ?, ?, ?, '[]', ?)",
            (user["id"], int(quiz_id), code, title or f"Challenge: {quiz['title']}", now_iso()),
        )
        ch = row_to_dict(conn.execute("SELECT * FROM quiz_challenges WHERE id = ?", (cur.lastrowid,)).fetchone())
        ch["leaderboard"] = []
    return json_ok({"challenge": ch}, status_code=201)


async def get_or_submit_challenge(request: Request) -> JSONResponse:
    code = request.path_params["challenge_code"].strip().upper()
    with get_db() as conn:
        ch = row_to_dict(
            conn.execute(
                "SELECT c.*, q.title AS quiz_title, q.questions_json FROM quiz_challenges c JOIN quizzes q ON q.id = c.quiz_id WHERE c.challenge_code = ?",
                (code,),
            ).fetchone()
        )
        if not ch:
            return json_error("Quiz challenge code not found.", status_code=404)

        if request.method == "GET":
            ch["questions"] = parse_json_field(ch["questions_json"], [])
            ch["leaderboard"] = parse_json_field(ch["leaderboard_json"], [])
            return json_ok({"challenge": ch})

        body = await read_json_body(request)
        player = str(body.get("player_name", "Student")).strip() or "Student"
        answers = body.get("answers", {})
        questions = parse_json_field(ch["questions_json"], [])
        score = sum(
            1 for i, q in enumerate(questions)
            if answers.get(str(i)) is not None and int(answers.get(str(i))) == int(q.get("correct_index", -1))
        )
        pct = round((score / max(len(questions), 1)) * 100, 1)
        lb = parse_json_field(ch["leaderboard_json"], [])
        lb.append({"player_name": player, "score": score, "total": len(questions), "percentage": pct, "submitted_at": now_iso()})
        lb.sort(key=lambda x: x["percentage"], reverse=True)
        conn.execute("UPDATE quiz_challenges SET leaderboard_json = ? WHERE id = ?", (json.dumps(lb[:25]), ch["id"]))
    return json_ok({"score": score, "total": len(questions), "percentage": pct, "leaderboard": lb})


social_research_routes = [
    Route("/api/dashboard/summary", get_dashboard_summary, methods=["GET"]),
    Route("/api/gamification/summary", get_gamification_summary, methods=["GET"]),
    Route("/api/study-room/log", log_study_room_session, methods=["POST"]),
    Route("/api/research/search", search_papers_route, methods=["GET"]),
    Route("/api/research/papers", list_saved_papers, methods=["GET"]),
    Route("/api/research/papers", save_research_paper, methods=["POST"]),
    Route("/api/research/papers/{paper_id:int}/analyze", analyze_research_paper, methods=["POST"]),
    Route("/api/together/spaces", list_shared_spaces, methods=["GET"]),
    Route("/api/together/spaces", create_shared_space, methods=["POST"]),
    Route("/api/together/spaces/{share_token:str}", join_shared_space, methods=["GET"]),
    Route("/api/together/spaces/{share_token:str}/messages", post_space_message, methods=["POST"]),
    Route("/api/together/challenges", create_quiz_challenge, methods=["POST"]),
    Route("/api/together/challenges/{challenge_code:str}", get_or_submit_challenge, methods=["GET", "POST"]),
]

