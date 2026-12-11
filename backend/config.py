"""Server-side configuration for StudyMate AI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

IS_SERVERLESS = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
_DEFAULT_STORAGE = Path("/tmp/studymate_storage") if IS_SERVERLESS else (BASE_DIR / "storage")

STORAGE_DIR = Path(os.getenv("STUDYMATE_STORAGE_DIR", str(_DEFAULT_STORAGE)))
UPLOADS_DIR = STORAGE_DIR / "uploads"
WALLPAPERS_DIR = STORAGE_DIR / "wallpapers"
AUDIO_DIR = STORAGE_DIR / "audio"
VISION_DIR = STORAGE_DIR / "vision"
DB_PATH = Path(os.getenv("STUDYMATE_DB_PATH", str(STORAGE_DIR / "studymate.db")))

DB_PATH.parent.mkdir(parents=True, exist_ok=True)
for _d in (STORAGE_DIR, UPLOADS_DIR, WALLPAPERS_DIR, AUDIO_DIR, VISION_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SECRET_KEY = os.getenv("STUDYMATE_SECRET_KEY", "")
if not SECRET_KEY:
    # Persist a local generated secret key so sessions survive restarts in dev
    _key_file = STORAGE_DIR / ".secret_key"
    if _key_file.exists():
        SECRET_KEY = _key_file.read_text(encoding="utf-8").strip()
    else:
        import secrets
        SECRET_KEY = secrets.token_urlsafe(48)
        _key_file.write_text(SECRET_KEY, encoding="utf-8")

MAX_PDF_SIZE_BYTES = int(os.getenv("MAX_PDF_SIZE_MB", "50")) * 1024 * 1024
MAX_IMAGE_SIZE_BYTES = int(os.getenv("MAX_IMAGE_SIZE_MB", "15")) * 1024 * 1024
SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "168"))  # 7 days

DEFAULT_AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").strip().lower()
ENV_GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()
ENV_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
ENV_GEMINI_VISION_MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash").strip()
ENV_GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "text-embedding-004").strip()

ENV_OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
ENV_OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
ENV_OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
ENV_OPENAI_VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini").strip()
ENV_OPENAI_TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "tts-1").strip()

ENV_VIDEO_PROVIDER = os.getenv("VIDEO_PROVIDER", "none").strip().lower()
ENV_VIDEO_API_URL = os.getenv("VIDEO_API_URL", "").strip()
ENV_VIDEO_API_KEY = os.getenv("VIDEO_API_KEY", "").strip()

