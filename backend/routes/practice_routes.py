"""Phase 3 routes: Flashcards (+ SM-2 spaced repetition), Quizzes, Interactive Diagrams, and My Learning Path."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.ai_service import generate_text
from backend.database import get_db, now_iso, parse_json_field, row_to_dict, rows_to_dicts
from backend.deps import award_xp_and_streak, handle_ai_exception, json_error, json_ok, read_json_body, require_ai_config, require_user
from backend.diagram_data import get_diagram_by_id, list_diagrams_summary, match_diagram_by_topic
from backend.pdf_service import get_document_full_text


# ---- FLASHCARDS ----

async def list_flashcard_decks(request: Request) -> JSONResponse:
    folder_id = request.query_params.get("folder_id")
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        sql = """
            SELECT d.*, f.name AS folder_name,
                (SELECT COUNT(*) FROM flashcards c WHERE c.deck_id = d.id) AS card_count,
                (SELECT COUNT(*) FROM flashcards c WHERE c.deck_id = d.id AND c.next_review_at <= ?) AS due_count
            FROM flashcard_decks d
            JOIN folders f ON f.id = d.folder_id
            WHERE d.user_id = ?
        """
        params: list[Any] = [now_iso(), user["id"]]
        if folder_id:
            sql += " AND d.folder_id = ?"
            params.append(int(folder_id))
        sql += " ORDER BY d.id DESC"
        decks = rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())
    return json_ok({"decks": decks})


async def get_deck_cards(request: Request) -> JSONResponse:
    deck_id = int(request.path_params["deck_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        deck = row_to_dict(conn.execute("SELECT * FROM flashcard_decks WHERE id = ? AND user_id = ?", (deck_id, user["id"])).fetchone())
        if not deck:
            return json_error("Deck not found.", status_code=404)
        cards = rows_to_dicts(
            conn.execute("SELECT * FROM flashcards WHERE deck_id = ? AND user_id = ? ORDER BY id ASC", (deck_id, user["id"])).fetchall()
        )
    return json_ok({"deck": deck, "cards": cards})


async def create_manual_deck(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    folder_id = body.get("folder_id")
    title = str(body.get("title", "")).strip()
    cards = body.get("cards", [])
    if not folder_id or not title:
        return json_error("Folder and deck title are required.")

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        folder = conn.execute("SELECT id FROM folders WHERE id = ? AND user_id = ?", (int(folder_id), user["id"])).fetchone()
        if not folder:
            return json_error("Folder not found.", status_code=404)
        ts = now_iso()
        cur = conn.execute(
            "INSERT INTO flashcard_decks (user_id, folder_id, document_id, title, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user["id"], int(folder_id), body.get("document_id"), title, str(body.get("description", "")), ts),
        )
        deck_id = cur.lastrowid
        for c in cards:
            q = str(c.get("question", "")).strip()
            a = str(c.get("answer", "")).strip()
            if q and a:
                conn.execute(
                    "INSERT INTO flashcards (deck_id, user_id, question, answer, difficulty, hint, next_review_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (deck_id, user["id"], q, a, str(c.get("difficulty", "medium")), str(c.get("hint", "")), ts, ts),
                )
        deck = row_to_dict(conn.execute("SELECT * FROM flashcard_decks WHERE id = ?", (deck_id,)).fetchone())
    return json_ok({"deck": deck}, status_code=201)


async def generate_flashcards_from_pdf(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    count = max(4, min(int(body.get("count", 10)), 25))
    difficulty = str(body.get("difficulty", "mixed")).lower()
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
        f"Generate {count} high-yield study flashcards from this document (difficulty preference: {difficulty}). "
        "Include a balanced mix of easy, medium, and difficult levels unless a specific level was requested. "
        "Return valid JSON: {'title': string, 'cards': [{'question': string, 'answer': string, 'difficulty': 'easy'|'medium'|'difficult', 'hint': string}]}.\n\n"
        f"Document: {doc['title']}\n\n{text}"
    )
    try:
        res = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    cards = res.get("cards") or []
    title = str(res.get("title") or f"{doc['title']} Flashcards")

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            "INSERT INTO flashcard_decks (user_id, folder_id, document_id, title, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user["id"], doc["folder_id"], doc["id"], title, f"Generated from {doc['original_filename']}", ts),
        )
        deck_id = cur.lastrowid
        for c in cards:
            conn.execute(
                "INSERT INTO flashcards (deck_id, user_id, question, answer, difficulty, hint, next_review_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    deck_id, user["id"],
                    str(c.get("question", "")).strip(),
                    str(c.get("answer", "")).strip(),
                    str(c.get("difficulty", "medium")).lower(),
                    str(c.get("hint", "")).strip(),
                    ts, ts,
                ),
            )
        xp = award_xp_and_streak(conn, user["id"], "flashcards_generated", xp=25, minutes=8, metadata={"deck_id": deck_id})
        saved_cards = rows_to_dicts(conn.execute("SELECT * FROM flashcards WHERE deck_id = ?", (deck_id,)).fetchall())
        deck = row_to_dict(conn.execute("SELECT * FROM flashcard_decks WHERE id = ?", (deck_id,)).fetchone())

    return json_ok({"deck": deck, "cards": saved_cards, "gamification": xp}, status_code=201)


async def review_flashcard(request: Request) -> JSONResponse:
    """SM-2 Spaced Repetition rating (rating: 1=Again/Forgot, 2=Hard, 3=Good, 4=Easy)."""
    card_id = int(request.path_params["card_id"])
    body = await read_json_body(request)
    rating = max(1, min(int(body.get("rating", 3)), 4))

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        card = row_to_dict(conn.execute("SELECT * FROM flashcards WHERE id = ? AND user_id = ?", (card_id, user["id"])).fetchone())
        if not card:
            return json_error("Flashcard not found.", status_code=404)

        ef = float(card["ease_factor"] or 2.5)
        reps = int(card["repetitions"] or 0)
        interval = int(card["interval_days"] or 0)
        mistakes = int(card["mistake_count"] or 0)

        if rating == 1:
            reps = 0
            interval = 0
            mistakes += 1
            next_review = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        else:
            q = {2: 3, 3: 4, 4: 5}[rating]
            ef = max(1.3, ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))
            reps += 1
            if reps == 1:
                interval = 1
            elif reps == 2:
                interval = 6
            else:
                interval = max(1, round(interval * ef))
            next_review = (datetime.now(timezone.utc) + timedelta(days=interval)).isoformat()

        conn.execute(
            """
            UPDATE flashcards
            SET ease_factor = ?, interval_days = ?, repetitions = ?, next_review_at = ?, last_rating = ?, mistake_count = ?
            WHERE id = ? AND user_id = ?
            """,
            (ef, interval, reps, next_review, rating, mistakes, card_id, user["id"]),
        )
        xp = award_xp_and_streak(conn, user["id"], "flashcard_review", xp=5, minutes=1, metadata={"card_id": card_id, "rating": rating})
        updated = row_to_dict(conn.execute("SELECT * FROM flashcards WHERE id = ?", (card_id,)).fetchone())

    return json_ok({"card": updated, "gamification": xp})


async def delete_flashcard_deck(request: Request) -> JSONResponse:
    deck_id = int(request.path_params["deck_id"])
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        cur = conn.execute("DELETE FROM flashcard_decks WHERE id = ? AND user_id = ?", (deck_id, user["id"]))
        if cur.rowcount == 0:
            return json_error("Deck not found.", status_code=404)
    return json_ok({"ok": True})


# ---- QUIZZES ----

async def list_quizzes(request: Request) -> JSONResponse:
    folder_id = request.query_params.get("folder_id")
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        sql = """
            SELECT q.*, f.name AS folder_name
            FROM quizzes q
            JOIN folders f ON f.id = q.folder_id
            WHERE q.user_id = ?
        """
        params: list[Any] = [user["id"]]
        if folder_id:
            sql += " AND q.folder_id = ?"
            params.append(int(folder_id))
        sql += " ORDER BY q.id DESC"
        quizzes = rows_to_dicts(conn.execute(sql, tuple(params)).fetchall())
        attempts = rows_to_dicts(
            conn.execute(
                """
                SELECT a.*, q.title AS quiz_title
                FROM quiz_attempts a
                JOIN quizzes q ON q.id = a.quiz_id
                WHERE a.user_id = ?
                ORDER BY a.id DESC LIMIT 30
                """,
                (user["id"],),
            ).fetchall()
        )
    for qz in quizzes:
        qz["questions"] = parse_json_field(qz.get("questions_json"), [])
    for a in attempts:
        a["weak_topics"] = parse_json_field(a.get("weak_topics_json"), [])
    return json_ok({"quizzes": quizzes, "attempts": attempts})


async def generate_quiz_from_pdf(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    count = max(3, min(int(body.get("count", 8)), 25))
    difficulty = str(body.get("difficulty", "medium")).lower()
    is_mock = 1 if body.get("is_mock_exam") else 0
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
        f"Generate {count} university-level multiple-choice questions (MCQs) at '{difficulty}' difficulty from this study PDF. "
        "Return valid JSON:\n"
        "{\n"
        "  'title': string,\n"
        "  'questions': [\n"
        "    {'id': 1, 'question': string, 'options': [4 strings], 'correct_index': 0|1|2|3, 'explanation': string, 'topic': string}\n"
        "  ]\n"
        "}\n\n"
        f"Document: {doc['title']}\n\n{text}"
    )
    try:
        res = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    questions = res.get("questions") or []
    title = str(res.get("title") or f"{doc['title']} Quiz ({difficulty.title()})")

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            "INSERT INTO quizzes (user_id, folder_id, document_id, title, difficulty, is_mock_exam, questions_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user["id"], doc["folder_id"], doc["id"], title, difficulty, is_mock, json.dumps(questions), ts),
        )
        quiz = row_to_dict(conn.execute("SELECT * FROM quizzes WHERE id = ?", (cur.lastrowid,)).fetchone())
        quiz["questions"] = questions
        xp = award_xp_and_streak(conn, user["id"], "quiz_generated", xp=20, minutes=5, metadata={"quiz_id": cur.lastrowid})

    return json_ok({"quiz": quiz, "gamification": xp}, status_code=201)


async def submit_quiz_attempt(request: Request) -> JSONResponse:
    quiz_id = int(request.path_params["quiz_id"])
    body = await read_json_body(request)
    answers = body.get("answers", {})  # {str(idx): selected_option_index}

    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        quiz = row_to_dict(conn.execute("SELECT * FROM quizzes WHERE id = ? AND user_id = ?", (quiz_id, user["id"])).fetchone())
        if not quiz:
            return json_error("Quiz not found.", status_code=404)

        questions = parse_json_field(quiz["questions_json"], [])
        total = len(questions)
        correct = 0
        weak_topics: list[str] = []
        breakdown: list[dict[str, Any]] = []

        for idx, q in enumerate(questions):
            chosen = answers.get(str(idx))
            if chosen is None:
                chosen = answers.get(idx)
            is_correct = chosen is not None and int(chosen) == int(q.get("correct_index", -1))
            if is_correct:
                correct += 1
            else:
                topic = str(q.get("topic") or quiz["title"]).strip()
                if topic and topic not in weak_topics:
                    weak_topics.append(topic)
            breakdown.append({
                "index": idx,
                "question": q.get("question"),
                "chosen_index": chosen,
                "correct_index": q.get("correct_index"),
                "is_correct": is_correct,
                "explanation": q.get("explanation", ""),
                "topic": q.get("topic", ""),
            })

        pct = round((correct / total) * 100, 1) if total else 0.0
        ts = now_iso()
        cur = conn.execute(
            """
            INSERT INTO quiz_attempts (quiz_id, user_id, answers_json, score, total_questions, percentage, weak_topics_json, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (quiz_id, user["id"], json.dumps(answers), correct, total, pct, json.dumps(weak_topics), ts),
        )
        xp = award_xp_and_streak(conn, user["id"], "quiz_completed", xp=max(15, correct * 8), minutes=10, metadata={"quiz_id": quiz_id, "percentage": pct})

    return json_ok({
        "attempt_id": cur.lastrowid,
        "score": correct,
        "total_questions": total,
        "percentage": pct,
        "weak_topics": weak_topics,
        "breakdown": breakdown,
        "gamification": xp,
    })


# ---- INTERACTIVE DIAGRAM STUDIO ----

async def list_diagrams(request: Request) -> JSONResponse:
    topic = request.query_params.get("topic", "").strip()
    if topic:
        matched = match_diagram_by_topic(topic)
        return json_ok({"diagrams": list_diagrams_summary(), "matched": matched})
    return json_ok({"diagrams": list_diagrams_summary()})


async def get_diagram(request: Request) -> JSONResponse:
    diagram_id = request.path_params["diagram_id"]
    diagram = get_diagram_by_id(diagram_id)
    if not diagram:
        return json_error("Diagram not found.", status_code=404)
    with get_db() as conn:
        user = require_user(request, conn)
        if user:
            award_xp_and_streak(conn, user["id"], "diagram_explore", xp=10, minutes=3, metadata={"diagram_id": diagram_id})
    return json_ok({"diagram": diagram})


# ---- MY LEARNING PATH ----

async def list_learning_paths(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        rows = rows_to_dicts(
            conn.execute(
                """
                SELECT lp.*, f.name AS folder_name, COALESCE(d.title, '') AS document_title
                FROM learning_paths lp
                JOIN folders f ON f.id = lp.folder_id
                LEFT JOIN documents d ON d.id = lp.document_id
                WHERE lp.user_id = ?
                ORDER BY lp.updated_at DESC
                """,
                (user["id"],),
            ).fetchall()
        )
    for r in rows:
        r["topics"] = parse_json_field(r.get("topics_json"), [])
    return json_ok({"learning_paths": rows})


async def generate_learning_path(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    doc_id = body.get("document_id")
    if not doc_id:
        return json_error("Please select a PDF document to build your learning path.")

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
        "Analyze this PDF and organize its chapters and subtopics into an optimal sequential learning roadmap ('MY LEARNING PATH'). "
        "Return valid JSON:\n"
        "{\n"
        "  'title': string,\n"
        "  'topics': [\n"
        "    {'id': 't1', 'order': 1, 'chapter': string, 'title': string, 'subtopics': [strings], 'estimated_minutes': 20, 'difficulty': 'easy'|'medium'|'hard', 'completed': false, 'is_difficult': false, 'recommended_action': string}\n"
        "  ]\n"
        "}\n\n"
        f"Document: {doc['title']}\n\n{text}"
    )
    try:
        res = await generate_text(cfg, prompt, expect_json=True)
    except Exception as exc:
        with get_db() as conn:
            return handle_ai_exception(exc, conn, user["id"])

    topics = res.get("topics") or []
    title = str(res.get("title") or f"{doc['title']} Learning Roadmap")

    with get_db() as conn:
        ts = now_iso()
        cur = conn.execute(
            "INSERT INTO learning_paths (user_id, folder_id, document_id, title, topics_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user["id"], doc["folder_id"], doc["id"], title, json.dumps(topics), ts, ts),
        )
        row = row_to_dict(conn.execute("SELECT * FROM learning_paths WHERE id = ?", (cur.lastrowid,)).fetchone())
        row["topics"] = topics
        xp = award_xp_and_streak(conn, user["id"], "learning_path_created", xp=25, minutes=5)

    return json_ok({"learning_path": row, "gamification": xp}, status_code=201)


async def update_learning_path_topic(request: Request) -> JSONResponse:
    path_id = int(request.path_params["path_id"])
    body = await read_json_body(request)
    topic_id = str(body.get("topic_id", ""))
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        row = row_to_dict(conn.execute("SELECT * FROM learning_paths WHERE id = ? AND user_id = ?", (path_id, user["id"])).fetchone())
        if not row:
            return json_error("Learning path not found.", status_code=404)
        topics = parse_json_field(row["topics_json"], [])
        changed = False
        for t in topics:
            if str(t.get("id")) == topic_id:
                if "completed" in body:
                    t["completed"] = bool(body["completed"])
                if "is_difficult" in body:
                    t["is_difficult"] = bool(body["is_difficult"])
                changed = True
                break
        if not changed:
            return json_error("Topic not found in learning path.", status_code=404)
        conn.execute(
            "UPDATE learning_paths SET topics_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(topics), now_iso(), path_id),
        )
        xp = award_xp_and_streak(conn, user["id"], "topic_completed", xp=20, minutes=10, metadata={"path_id": path_id, "topic_id": topic_id})
    return json_ok({"topics": topics, "gamification": xp})


practice_routes = [
    Route("/api/flashcards/decks", list_flashcard_decks, methods=["GET"]),
    Route("/api/flashcards/decks", create_manual_deck, methods=["POST"]),
    Route("/api/flashcards/decks/{deck_id:int}", get_deck_cards, methods=["GET"]),
    Route("/api/flashcards/decks/{deck_id:int}", delete_flashcard_deck, methods=["DELETE"]),
    Route("/api/flashcards/generate", generate_flashcards_from_pdf, methods=["POST"]),
    Route("/api/flashcards/cards/{card_id:int}/review", review_flashcard, methods=["POST"]),
    Route("/api/quizzes", list_quizzes, methods=["GET"]),
    Route("/api/quizzes/generate", generate_quiz_from_pdf, methods=["POST"]),
    Route("/api/quizzes/{quiz_id:int}/submit", submit_quiz_attempt, methods=["POST"]),
    Route("/api/diagrams", list_diagrams, methods=["GET"]),
    Route("/api/diagrams/{diagram_id:str}", get_diagram, methods=["GET"]),
    Route("/api/learning-paths", list_learning_paths, methods=["GET"]),
    Route("/api/learning-paths/generate", generate_learning_path, methods=["POST"]),
    Route("/api/learning-paths/{path_id:int}/topic", update_learning_path_topic, methods=["PUT"]),
]

