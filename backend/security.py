"""Security helpers: password hashing, token signing, symmetric encryption, file safety."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from backend.config import SECRET_KEY


def _derive_fernet_key() -> bytes:
    digest = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


_FERNET = Fernet(_derive_fernet_key())


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte hex salt."""
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return dk.hex(), salt


def verify_password(password: str, expected_hash: str, salt: str) -> bool:
    """Constant-time verification of a password against its stored hash and salt."""
    computed, _ = hash_password(password, salt=salt)
    return hmac.compare_digest(computed, expected_hash)


def hash_token(token: str) -> str:
    """Hash a bearer/session/reset token using SHA-256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def encrypt_dict(data: dict[str, Any]) -> str:
    """Encrypt a dictionary (e.g. user-configured API keys) for server-side storage."""
    raw = json.dumps(data).encode("utf-8")
    return _FERNET.encrypt(raw).decode("utf-8")


def decrypt_dict(token: str | None) -> dict[str, Any]:
    """Decrypt a stored encrypted dictionary."""
    if not token:
        return {}
    try:
        raw = _FERNET.decrypt(token.encode("utf-8"))
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (InvalidToken, json.JSONDecodeError, ValueError):
        return {}


def safe_filename(name: str, fallback: str = "document.pdf") -> str:
    """Sanitize an uploaded filename to prevent path traversal or invalid characters."""
    base = Path(name).name.strip()
    cleaned = "".join(ch if ch.isalnum() or ch in (" ", ".", "-", "_") else "_" for ch in base)
    cleaned = cleaned.strip(". ")
    return cleaned or fallback


def validate_pdf_bytes(data: bytes, max_bytes: int) -> tuple[bool, str]:
    """Verify file size and PDF magic header."""
    if not data:
        return False, "Uploaded file is empty."
    if len(data) > max_bytes:
        return False, f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        return False, "Invalid file type. Only valid PDF documents (%PDF-) are accepted."
    return True, ""


def validate_image_bytes(data: bytes, max_bytes: int) -> tuple[bool, str, str]:
    """Verify image magic bytes (PNG, JPEG, WEBP, GIF) and size."""
    if not data:
        return False, "Uploaded image is empty.", ""
    if len(data) > max_bytes:
        return False, f"Image exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.", ""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True, "", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return True, "", "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True, "", "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return True, "", "image/gif"
    return False, "Unsupported image format. Please upload PNG, JPEG, WEBP, or GIF.", ""


def ensure_within_dir(base_dir: Path, target: Path) -> Path:
    """Ensure target resolves inside base_dir to prevent path traversal."""
    resolved_base = base_dir.resolve()
    resolved_target = target.resolve()
    if resolved_base not in resolved_target.parents and resolved_target != resolved_base:
        raise ValueError("Invalid storage path.")
    return resolved_target

