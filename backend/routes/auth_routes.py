"""Authentication, student profile, password recovery, StudyVerse preferences, AI integrations, and backup routes."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.ai_service import get_effective_ai_config, public_integration_status
from backend.config import MAX_IMAGE_SIZE_BYTES, SESSION_TTL_HOURS, WALLPAPERS_DIR
from backend.database import DEFAULT_DASHBOARD_LAYOUT, export_user_backup, get_db, now_iso, parse_json_field, row_to_dict
from backend.deps import SESSION_COOKIE_NAME, json_error, json_ok, read_json_body, require_user
from backend.security import (
    decrypt_dict,
    encrypt_dict,
    ensure_within_dir,
    generate_token,
    hash_password,
    hash_token,
    safe_filename,
    validate_image_bytes,
    verify_password,
)


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "university": user.get("university", ""),
        "major": user.get("major", ""),
        "year_of_study": user.get("year_of_study", ""),
        "avatar_color": user.get("avatar_color", "#6366f1"),
        "xp": user.get("xp", 0),
        "level": user.get("level", 1),
        "streak_days": user.get("streak_days", 0),
        "daily_goal_minutes": user.get("daily_goal_minutes", 60),
        "created_at": user.get("created_at", ""),
    }


def _create_default_user_records(conn: Any, user_id: int, ts: str) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO user_preferences (user_id, dashboard_layout_json, updated_at)
        VALUES (?, ?, ?)
        """,
        (user_id, json.dumps(DEFAULT_DASHBOARD_LAYOUT), ts),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO user_integrations (user_id, updated_at)
        VALUES (?, ?)
        """,
        (user_id, ts),
    )
    # Seed starter subject folders so the library feels organized immediately
    starters = [
        ("Biotechnology", "#10b981", "dna", ["Unit 1", "Unit 2"]),
        ("Microbiology", "#6366f1", "microscope", ["Unit 1"]),
        ("Bioinformatics", "#06b6d4", "cpu", ["Unit 1"]),
    ]
    for name, color, icon, units in starters:
        cur = conn.execute(
            """
            INSERT INTO folders (user_id, parent_id, name, description, color, icon, is_subject_root, created_at, updated_at)
            VALUES (?, NULL, ?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, name, f"{name} course materials & AI study resources", color, icon, ts, ts),
        )
        parent_id = cur.lastrowid
        for unit in units:
            conn.execute(
                """
                INSERT INTO folders (user_id, parent_id, name, description, color, icon, is_subject_root, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'folder', 0, ?, ?)
                """,
                (user_id, parent_id, unit, f"{name} — {unit}", color, ts, ts),
            )


def _issue_session(conn: Any, user_id: int) -> tuple[str, str]:
    token = generate_token(32)
    expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS)).isoformat()
    conn.execute(
        "INSERT INTO sessions (user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (user_id, hash_token(token), expires, now_iso()),
    )
    return token, expires


def _build_session_response(payload: dict[str, Any], token: str, status_code: int = 200) -> JSONResponse:
    resp = JSONResponse(payload, status_code=status_code)
    resp.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return resp


async def register(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    full_name = str(body.get("full_name", "")).strip()
    university = str(body.get("university", "")).strip()
    major = str(body.get("major", "")).strip()

    if not email or "@" not in email:
        return json_error("Please enter a valid email address.")
    if len(password) < 6:
        return json_error("Password must be at least 6 characters long.")
    if not full_name:
        return json_error("Please enter your full name.")

    pw_hash, salt = hash_password(password)
    ts = now_iso()

    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            return json_error("An account with this email already exists.", status_code=409)

        cur = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, salt, university, major, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (email, full_name, pw_hash, salt, university, major, ts),
        )
        user_id = cur.lastrowid
        _create_default_user_records(conn, user_id, ts)
        token, _ = _issue_session(conn, user_id)
        user = row_to_dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())
        prefs = _get_prefs_dict(conn, user_id)
        integrations = public_integration_status(get_effective_ai_config(conn, user_id))

    return _build_session_response(
        {"user": _public_user(user), "preferences": prefs, "integrations": integrations, "token": token},
        token,
        status_code=201,
    )


async def login(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))

    if not email or not password:
        return json_error("Email and password are required.")

    with get_db() as conn:
        user = row_to_dict(conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())
        if not user or not verify_password(password, user["password_hash"], user["salt"]):
            return json_error("Invalid email or password.", status_code=401)
        token, _ = _issue_session(conn, user["id"])
        prefs = _get_prefs_dict(conn, user["id"])
        integrations = public_integration_status(get_effective_ai_config(conn, user["id"]))

    return _build_session_response(
        {"user": _public_user(user), "preferences": prefs, "integrations": integrations, "token": token},
        token,
    )


async def logout(request: Request) -> JSONResponse:
    from backend.deps import extract_session_token
    token = extract_session_token(request)
    if token:
        with get_db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return resp


async def request_password_reset(request: Request) -> JSONResponse:
    """Generate a time-limited recovery code for password reset."""
    body = await read_json_body(request)
    email = str(body.get("email", "")).strip().lower()
    if not email:
        return json_error("Email is required.")

    with get_db() as conn:
        user = row_to_dict(conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone())
        if not user:
            return json_ok({"ok": True, "message": "If an account exists for that email, a recovery code has been generated."})

        code = f"SM-{secrets.token_hex(3).upper()}"
        expires = (datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat()
        conn.execute(
            "INSERT INTO password_resets (user_id, reset_code_hash, expires_at, used, created_at) VALUES (?, ?, ?, 0, ?)",
            (user["id"], hash_token(code), expires, now_iso()),
        )

    # In a local self-hosted deployment without SMTP, surface the generated recovery token clearly
    # for the user in this local session response, while still hashing it in DB and expiring in 20m.
    return json_ok({
        "ok": True,
        "message": "Recovery code generated (valid for 20 minutes). No external email server is configured, so use this local recovery code:",
        "local_recovery_code": code,
    })


async def confirm_password_reset(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    email = str(body.get("email", "")).strip().lower()
    code = str(body.get("code", "")).strip().upper()
    new_password = str(body.get("new_password", ""))

    if not email or not code or len(new_password) < 6:
        return json_error("Valid email, recovery code, and new password (min 6 chars) are required.")

    with get_db() as conn:
        user = row_to_dict(conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone())
        if not user:
            return json_error("Invalid recovery request.", status_code=400)

        now = now_iso()
        reset_row = row_to_dict(
            conn.execute(
                """
                SELECT * FROM password_resets
                WHERE user_id = ? AND reset_code_hash = ? AND used = 0 AND expires_at > ?
                ORDER BY id DESC LIMIT 1
                """,
                (user["id"], hash_token(code), now),
            ).fetchone()
        )
        if not reset_row:
            return json_error("Invalid or expired recovery code.", status_code=400)

        pw_hash, salt = hash_password(new_password)
        conn.execute("UPDATE users SET password_hash = ?, salt = ? WHERE id = ?", (pw_hash, salt, user["id"]))
        conn.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (reset_row["id"],))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))

    return json_ok({"ok": True, "message": "Password reset successful. Please log in with your new password."})


def _get_prefs_dict(conn: Any, user_id: int) -> dict[str, Any]:
    row = row_to_dict(conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone())
    if not row:
        return {
            "theme_id": "midnight-dark",
            "color_mode": "dark",
            "accent_color": "",
            "font_family": "Inter",
            "button_style": "rounded",
            "card_style": "glass",
            "sidebar_style": "solid",
            "wallpaper_url": "",
            "bg_brightness": 1.0,
            "bg_blur": 0,
            "dashboard_layout": DEFAULT_DASHBOARD_LAYOUT,
            "study_room_theme": "hogwarts-library",
            "custom_shortcuts": [],
        }
    return {
        "theme_id": row["theme_id"],
        "color_mode": row["color_mode"],
        "accent_color": row["accent_color"],
        "font_family": row["font_family"],
        "button_style": row["button_style"],
        "card_style": row["card_style"],
        "sidebar_style": row["sidebar_style"],
        "wallpaper_url": row["wallpaper_url"],
        "bg_brightness": row["bg_brightness"],
        "bg_blur": row["bg_blur"],
        "dashboard_layout": parse_json_field(row["dashboard_layout_json"], DEFAULT_DASHBOARD_LAYOUT),
        "study_room_theme": row["study_room_theme"],
        "custom_shortcuts": parse_json_field(row["custom_shortcuts_json"], []),
    }


async def get_me(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        prefs = _get_prefs_dict(conn, user["id"])
        integrations = public_integration_status(get_effective_ai_config(conn, user["id"]))
        return json_ok({"user": _public_user(user), "preferences": prefs, "integrations": integrations})


async def update_profile(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)

        full_name = str(body.get("full_name", user["full_name"])).strip() or user["full_name"]
        university = str(body.get("university", user.get("university", ""))).strip()
        major = str(body.get("major", user.get("major", ""))).strip()
        year_of_study = str(body.get("year_of_study", user.get("year_of_study", ""))).strip()
        avatar_color = str(body.get("avatar_color", user.get("avatar_color", "#6366f1"))).strip()
        daily_goal = int(body.get("daily_goal_minutes", user.get("daily_goal_minutes", 60)) or 60)
        daily_goal = max(10, min(daily_goal, 720))

        conn.execute(
            """
            UPDATE users
            SET full_name = ?, university = ?, major = ?, year_of_study = ?, avatar_color = ?, daily_goal_minutes = ?
            WHERE id = ?
            """,
            (full_name, university, major, year_of_study, avatar_color, daily_goal, user["id"]),
        )
        updated = row_to_dict(conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone())
        return json_ok({"user": _public_user(updated)})


async def update_preferences(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)

        current = _get_prefs_dict(conn, user["id"])
        merged = {
            "theme_id": str(body.get("theme_id", current["theme_id"])),
            "color_mode": str(body.get("color_mode", current["color_mode"])),
            "accent_color": str(body.get("accent_color", current["accent_color"])),
            "font_family": str(body.get("font_family", current["font_family"])),
            "button_style": str(body.get("button_style", current["button_style"])),
            "card_style": str(body.get("card_style", current["card_style"])),
            "sidebar_style": str(body.get("sidebar_style", current["sidebar_style"])),
            "wallpaper_url": str(body.get("wallpaper_url", current["wallpaper_url"])),
            "bg_brightness": float(body.get("bg_brightness", current["bg_brightness"])),
            "bg_blur": int(body.get("bg_blur", current["bg_blur"])),
            "dashboard_layout": body.get("dashboard_layout", current["dashboard_layout"]),
            "study_room_theme": str(body.get("study_room_theme", current["study_room_theme"])),
            "custom_shortcuts": body.get("custom_shortcuts", current["custom_shortcuts"]),
        }
        conn.execute(
            """
            INSERT INTO user_preferences (
                user_id, theme_id, color_mode, accent_color, font_family, button_style, card_style,
                sidebar_style, wallpaper_url, bg_brightness, bg_blur, dashboard_layout_json,
                study_room_theme, custom_shortcuts_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                theme_id=excluded.theme_id,
                color_mode=excluded.color_mode,
                accent_color=excluded.accent_color,
                font_family=excluded.font_family,
                button_style=excluded.button_style,
                card_style=excluded.card_style,
                sidebar_style=excluded.sidebar_style,
                wallpaper_url=excluded.wallpaper_url,
                bg_brightness=excluded.bg_brightness,
                bg_blur=excluded.bg_blur,
                dashboard_layout_json=excluded.dashboard_layout_json,
                study_room_theme=excluded.study_room_theme,
                custom_shortcuts_json=excluded.custom_shortcuts_json,
                updated_at=excluded.updated_at
            """,
            (
                user["id"],
                merged["theme_id"],
                merged["color_mode"],
                merged["accent_color"],
                merged["font_family"],
                merged["button_style"],
                merged["card_style"],
                merged["sidebar_style"],
                merged["wallpaper_url"],
                merged["bg_brightness"],
                merged["bg_blur"],
                json.dumps(merged["dashboard_layout"]),
                merged["study_room_theme"],
                json.dumps(merged["custom_shortcuts"]),
                now_iso(),
            ),
        )
        return json_ok({"preferences": merged})


async def upload_wallpaper(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        user_id = user["id"]

    form = await request.form()
    file = form.get("file")
    if file is None:
        return json_error("No wallpaper file provided.")
    raw = await file.read()
    ok, msg, mime = validate_image_bytes(raw, MAX_IMAGE_SIZE_BYTES)
    if not ok:
        return json_error(msg)

    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}[mime]
    user_dir = WALLPAPERS_DIR / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    fname = f"wallpaper_{secrets.token_hex(6)}{ext}"
    target = ensure_within_dir(user_dir, user_dir / fname)
    target.write_bytes(raw)
    url = f"/api/auth/wallpaper/{user_id}/{fname}"

    with get_db() as conn:
        conn.execute(
            "UPDATE user_preferences SET wallpaper_url = ?, updated_at = ? WHERE user_id = ?",
            (url, now_iso(), user_id),
        )
    return json_ok({"wallpaper_url": url})


async def serve_wallpaper(request: Request) -> Any:
    from starlette.responses import FileResponse
    user_id = int(request.path_params["user_id"])
    filename = safe_filename(request.path_params["filename"], "wallpaper.png")
    with get_db() as conn:
        user = require_user(request, conn)
        if not user or user["id"] != user_id:
            return json_error("Forbidden.", status_code=403)
    target = ensure_within_dir(WALLPAPERS_DIR / str(user_id), WALLPAPERS_DIR / str(user_id) / filename)
    if not target.exists():
        return json_error("Wallpaper not found.", status_code=404)
    return FileResponse(str(target))


async def get_integrations(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        cfg = get_effective_ai_config(conn, user["id"])
        return json_ok({"integrations": public_integration_status(cfg)})


async def update_integrations(request: Request) -> JSONResponse:
    body = await read_json_body(request)
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)

        existing = row_to_dict(
            conn.execute("SELECT * FROM user_integrations WHERE user_id = ?", (user["id"],)).fetchone()
        )
        keys = decrypt_dict(existing["encrypted_keys_json"]) if existing else {}

        for key_field in ("gemini_api_key", "openai_api_key", "openai_base_url", "video_api_url", "video_api_key"):
            if key_field in body:
                val = str(body[key_field] or "").strip()
                if val:
                    keys[key_field] = val
                elif body.get(f"clear_{key_field}"):
                    keys.pop(key_field, None)

        ai_provider = str(body.get("ai_provider", existing["ai_provider"] if existing else "gemini")).strip().lower()
        text_model = str(body.get("text_model", existing["text_model"] if existing else "")).strip()
        vision_model = str(body.get("vision_model", existing["vision_model"] if existing else "")).strip()
        tts_provider = str(body.get("tts_provider", existing["tts_provider"] if existing else "browser")).strip().lower()
        video_provider = str(body.get("video_provider", existing["video_provider"] if existing else "none")).strip().lower()

        conn.execute(
            """
            INSERT INTO user_integrations (user_id, ai_provider, text_model, vision_model, tts_provider, video_provider, encrypted_keys_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                ai_provider=excluded.ai_provider,
                text_model=excluded.text_model,
                vision_model=excluded.vision_model,
                tts_provider=excluded.tts_provider,
                video_provider=excluded.video_provider,
                encrypted_keys_json=excluded.encrypted_keys_json,
                updated_at=excluded.updated_at
            """,
            (user["id"], ai_provider, text_model, vision_model, tts_provider, video_provider, encrypt_dict(keys), now_iso()),
        )
        cfg = get_effective_ai_config(conn, user["id"])
        return json_ok({"integrations": public_integration_status(cfg)})


async def download_backup(request: Request) -> JSONResponse:
    with get_db() as conn:
        user = require_user(request, conn)
        if not user:
            return json_error("Not authenticated.", status_code=401)
        backup = export_user_backup(conn, user["id"])
    return JSONResponse(
        backup,
        headers={"Content-Disposition": f'attachment; filename="studymate_backup_user_{user["id"]}.json"'},
    )


auth_routes = [
    Route("/api/auth/register", register, methods=["POST"]),
    Route("/api/auth/login", login, methods=["POST"]),
    Route("/api/auth/logout", logout, methods=["POST"]),
    Route("/api/auth/password-reset/request", request_password_reset, methods=["POST"]),
    Route("/api/auth/password-reset/confirm", confirm_password_reset, methods=["POST"]),
    Route("/api/auth/me", get_me, methods=["GET"]),
    Route("/api/auth/profile", update_profile, methods=["PUT"]),
    Route("/api/auth/preferences", update_preferences, methods=["PUT"]),
    Route("/api/auth/wallpaper", upload_wallpaper, methods=["POST"]),
    Route("/api/auth/wallpaper/{user_id:int}/{filename:str}", serve_wallpaper, methods=["GET"]),
    Route("/api/auth/integrations", get_integrations, methods=["GET"]),
    Route("/api/auth/integrations", update_integrations, methods=["PUT"]),
    Route("/api/auth/backup", download_backup, methods=["GET"]),
]

