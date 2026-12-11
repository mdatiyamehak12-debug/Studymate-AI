"""Shared request helpers, authentication dependency, XP & badge awarding."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse

from backend.ai_service import AINotConfiguredError, AIProviderError, get_effective_ai_config, public_integration_status
from backend.database import get_db, now_iso, row_to_dict
from backend.security import hash_token

SESSION_COOKIE_NAME = "studymate_session"


def json_ok(data: Any = None, status_code: int = 200) -> JSONResponse:
    return JSONResponse(data if data is not None else {"ok": True}, status_code=status_code)


def json_error(message: str, status_code: int = 400, extra: dict[str, Any] | None = None) -> JSONResponse:
    payload: dict[str, Any] = {"error": message}
    if extra:
        payload.update(extra)
    return JSONResponse(payload, status_code=status_code)


async def read_json_body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def extract_session_token(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(SESSION_COOKIE_NAME, "").strip()


def require_user(request: Request, conn: Any) -> dict[str, Any] | None:
    token = extract_session_token(request)
    if not token:
        return None
    token_hash = hash_token(token)
    now = now_iso()
    row = conn.execute(
        """
        SELECT u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = ? AND s.expires_at > ?
        """,
        (token_hash, now),
    ).fetchone()
    return row_to_dict(row)


def require_ai_config(conn: Any, user_id: int) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    cfg = get_effective_ai_config(conn, user_id)
    if not cfg["llm_configured"]:
        return None, JSONResponse(
            {
                "error": "AI service is not configured yet.",
                "code": "AI_NOT_CONFIGURED",
                "integration_status": public_integration_status(cfg),
                "message": (
                    "No AI API key is configured on the server. "
                    "Add GEMINI_API_KEY or OPENAI_API_KEY in .env or Settings -> AI Integrations to enable AI generation."
                ),
            },
            status_code=503,
        )
    return cfg, None


def handle_ai_exception(exc: Exception, conn: Any, user_id: int) -> JSONResponse:
    cfg = get_effective_ai_config(conn, user_id)
    if isinstance(exc, AINotConfiguredError):
        return JSONResponse(
            {
                "error": str(exc),
                "code": "AI_NOT_CONFIGURED",
                "integration_status": public_integration_status(cfg),
            },
            status_code=503,
        )
    if isinstance(exc, AIProviderError):
        return JSONResponse(
            {
                "error": str(exc),
                "code": "AI_PROVIDER_ERROR",
                "integration_status": public_integration_status(cfg),
            },
            status_code=502,
        )
    return json_error(f"Unexpected error: {exc}", status_code=500)


BADGE_DEFINITIONS = [
    ("first_upload", "Library Architect", "Uploaded your first study PDF to My Library."),
    ("note_scholar", "Note Scholar", "Created or generated 3 study notes."),
    ("quiz_master", "Quiz Master", "Completed a quiz with 80% or higher accuracy."),
    ("streak_3", "3-Day Momentum", "Maintained a 3-day consecutive study streak."),
    ("streak_7", "Weekly Legend", "Maintained a 7-day consecutive study streak."),
    ("flashcard_pro", "Memory Ace", "Reviewed 10 flashcards in Revision Mode."),
    ("diagram_explorer", "Visual Thinker", "Explored interactive scientific diagrams."),
    ("xp_500", "Rising Scholar", "Earned 500+ total XP on StudyMate AI."),
]


def award_xp_and_streak(
    conn: Any,
    user_id: int,
    activity_type: str,
    xp: int,
    minutes: int = 5,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Record a study activity, award XP, update level/streak, and unlock badges."""
    ts = now_iso()
    today = datetime.now(timezone.utc).date().isoformat()
    yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()

    user = conn.execute("SELECT xp, level, streak_days, last_study_date FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        return {"xp_awarded": 0}

    new_xp = int(user["xp"] or 0) + xp
    new_level = max(1, (new_xp // 200) + 1)
    last_date = user["last_study_date"] or ""
    streak = int(user["streak_days"] or 0)

    if last_date == today:
        pass
    elif last_date == yesterday:
        streak += 1
    else:
        streak = 1

    conn.execute(
        "UPDATE users SET xp = ?, level = ?, streak_days = ?, last_study_date = ? WHERE id = ?",
        (new_xp, new_level, streak, today, user_id),
    )
    conn.execute(
        "INSERT INTO study_logs (user_id, activity_type, minutes, xp_earned, metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, activity_type, minutes, xp, json.dumps(metadata or {}), ts),
    )

    # Check badge unlocks
    unlocked: list[str] = []
    checks = {
        "first_upload": conn.execute("SELECT COUNT(*) FROM documents WHERE user_id = ?", (user_id,)).fetchone()[0] >= 1,
        "note_scholar": conn.execute("SELECT COUNT(*) FROM notes WHERE user_id = ?", (user_id,)).fetchone()[0] >= 3,
        "quiz_master": conn.execute("SELECT COUNT(*) FROM quiz_attempts WHERE user_id = ? AND percentage >= 80", (user_id,)).fetchone()[0] >= 1,
        "streak_3": streak >= 3,
        "streak_7": streak >= 7,
        "flashcard_pro": conn.execute("SELECT COUNT(*) FROM study_logs WHERE user_id = ? AND activity_type = 'flashcard_review'", (user_id,)).fetchone()[0] >= 10,
        "diagram_explorer": conn.execute("SELECT COUNT(*) FROM study_logs WHERE user_id = ? AND activity_type = 'diagram_explore'", (user_id,)).fetchone()[0] >= 1,
        "xp_500": new_xp >= 500,
    }
    for code, title, desc in BADGE_DEFINITIONS:
        if checks.get(code):
            cur = conn.execute(
                "INSERT OR IGNORE INTO user_badges (user_id, badge_code, title, description, unlocked_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, code, title, desc, ts),
            )
            if cur.rowcount > 0:
                unlocked.append(title)

    return {
        "xp_awarded": xp,
        "total_xp": new_xp,
        "level": new_level,
        "streak_days": streak,
        "new_badges": unlocked,
    }

