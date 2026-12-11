"""Server-side AI gateway for Gemini, OpenAI/compatible, Vision, TTS, and Video APIs.

Strictly never fabricates AI responses when keys are not configured.
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

import httpx

from backend.config import (
    DEFAULT_AI_PROVIDER,
    ENV_GEMINI_API_KEY,
    ENV_GEMINI_EMBED_MODEL,
    ENV_GEMINI_MODEL,
    ENV_GEMINI_VISION_MODEL,
    ENV_OPENAI_API_KEY,
    ENV_OPENAI_BASE_URL,
    ENV_OPENAI_MODEL,
    ENV_OPENAI_TTS_MODEL,
    ENV_OPENAI_VISION_MODEL,
    ENV_VIDEO_API_KEY,
    ENV_VIDEO_API_URL,
    ENV_VIDEO_PROVIDER,
)
from backend.database import row_to_dict
from backend.security import decrypt_dict


class AINotConfiguredError(RuntimeError):
    """Raised when an AI capability is requested without a configured API key."""


class AIProviderError(RuntimeError):
    """Raised when an upstream AI provider call fails."""


def get_effective_ai_config(conn: Any, user_id: int | None = None) -> dict[str, Any]:
    """Resolve effective AI configuration from user encrypted settings + server env."""
    user_row = None
    user_keys: dict[str, Any] = {}
    if user_id is not None:
        user_row = row_to_dict(
            conn.execute("SELECT * FROM user_integrations WHERE user_id = ?", (user_id,)).fetchone()
        )
        if user_row:
            user_keys = decrypt_dict(user_row.get("encrypted_keys_json"))

    provider = (user_row.get("ai_provider") if user_row else None) or DEFAULT_AI_PROVIDER
    gemini_key = user_keys.get("gemini_api_key") or ENV_GEMINI_API_KEY
    openai_key = user_keys.get("openai_api_key") or ENV_OPENAI_API_KEY
    openai_base = (user_keys.get("openai_base_url") or ENV_OPENAI_BASE_URL).rstrip("/")

    # Auto-select configured provider if default has no key but another does
    if provider == "gemini" and not gemini_key and openai_key:
        provider = "openai"
    elif provider in ("openai", "openai_compatible") and not openai_key and gemini_key:
        provider = "gemini"

    text_model = (user_row.get("text_model") if user_row else None) or (
        ENV_GEMINI_MODEL if provider == "gemini" else ENV_OPENAI_MODEL
    )
    vision_model = (user_row.get("vision_model") if user_row else None) or (
        ENV_GEMINI_VISION_MODEL if provider == "gemini" else ENV_OPENAI_VISION_MODEL
    )
    tts_provider = (user_row.get("tts_provider") if user_row else None) or (
        "openai" if openai_key else "browser"
    )
    video_provider = (user_row.get("video_provider") if user_row else None) or ENV_VIDEO_PROVIDER
    video_url = user_keys.get("video_api_url") or ENV_VIDEO_API_URL
    video_key = user_keys.get("video_api_key") or ENV_VIDEO_API_KEY

    llm_ready = (provider == "gemini" and bool(gemini_key)) or (
        provider in ("openai", "openai_compatible") and bool(openai_key)
    )
    return {
        "provider": provider,
        "gemini_api_key": gemini_key,
        "openai_api_key": openai_key,
        "openai_base_url": openai_base,
        "text_model": text_model,
        "vision_model": vision_model,
        "embed_model": ENV_GEMINI_EMBED_MODEL,
        "tts_provider": tts_provider,
        "tts_model": ENV_OPENAI_TTS_MODEL,
        "video_provider": video_provider,
        "video_api_url": video_url,
        "video_api_key": video_key,
        "llm_configured": llm_ready,
        "vision_configured": llm_ready,
        "server_tts_configured": bool(openai_key) and tts_provider == "openai",
        "video_service_configured": bool(video_url and video_key and video_provider != "none"),
    }


def public_integration_status(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return safe integration status metadata without exposing secrets."""
    return {
        "provider": cfg["provider"],
        "text_model": cfg["text_model"],
        "vision_model": cfg["vision_model"],
        "llm_configured": cfg["llm_configured"],
        "vision_configured": cfg["vision_configured"],
        "tts_provider": cfg["tts_provider"],
        "server_tts_configured": cfg["server_tts_configured"],
        "video_provider": cfg["video_provider"],
        "video_service_configured": cfg["video_service_configured"],
        "has_gemini_key": bool(cfg["gemini_api_key"]),
        "has_openai_key": bool(cfg["openai_api_key"]),
    }


def _extract_json_block(text: str) -> Any:
    """Extract JSON from a model response that may contain markdown code fences."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    return json.loads(cleaned)


async def generate_text(
    cfg: dict[str, Any],
    prompt: str,
    system_prompt: str = "You are StudyMate AI, an expert university-level educational assistant.",
    temperature: float = 0.4,
    expect_json: bool = False,
) -> str | Any:
    """Invoke the configured server-side LLM."""
    if not cfg["llm_configured"]:
        raise AINotConfiguredError(
            "No AI language model API key is configured on the server. "
            "Configure GEMINI_API_KEY or OPENAI_API_KEY in .env or Settings -> AI Integrations."
        )

    if cfg["provider"] == "gemini":
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=cfg["gemini_api_key"])
            config_kwargs: dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": temperature,
            }
            if expect_json:
                config_kwargs["response_mime_type"] = "application/json"

            response = client.models.generate_content(
                model=cfg["text_model"],
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            text = (response.text or "").strip()
            if not text:
                raise AIProviderError("Gemini returned an empty response.")
            return _extract_json_block(text) if expect_json else text
        except AINotConfiguredError:
            raise
        except json.JSONDecodeError as exc:
            raise AIProviderError(f"Model returned invalid JSON: {exc}") from exc
        except Exception as exc:
            raise AIProviderError(f"Gemini request failed: {exc}") from exc

    # OpenAI or OpenAI-compatible HTTP endpoint
    headers = {
        "Authorization": f"Bearer {cfg['openai_api_key']}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": cfg["text_model"],
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
    }
    if expect_json:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(f"{cfg['openai_base_url']}/chat/completions", headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(f"OpenAI-compatible API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        text = data["choices"][0]["message"]["content"].strip()
        if expect_json:
            return _extract_json_block(text)
        return text


async def analyze_image_with_vision(
    cfg: dict[str, Any],
    image_bytes: bytes,
    mime_type: str,
    prompt: str,
    rag_context: str = "",
) -> dict[str, Any]:
    """Analyze an uploaded study image/diagram using a vision-capable model."""
    if not cfg["vision_configured"]:
        raise AINotConfiguredError(
            "No Vision-capable AI API key is configured. "
            "Configure GEMINI_API_KEY or OPENAI_API_KEY in .env or Settings -> AI Integrations."
        )

    system_prompt = (
        "You are StudyMate AI Vision Tutor. Analyze the uploaded educational image, screenshot, diagram, or handwritten notes. "
        "Return valid JSON with keys: "
        "'extracted_text' (string of all readable text/labels), "
        "'identified_components' (list of objects {name, role}), "
        "'step_by_step_explanation' (markdown string explaining the diagram or question clearly), "
        "'simplified_summary' (concise student-friendly takeaway), "
        "'pdf_connections' (how this connects to the provided course PDF context, or empty string if none)."
    )
    user_text = f"Student Question: {prompt}\n\nRelevant Course PDF Context:\n{rag_context or 'None provided.'}"

    if cfg["provider"] == "gemini":
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=cfg["gemini_api_key"])
            image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            response = client.models.generate_content(
                model=cfg["vision_model"],
                contents=[image_part, user_text],
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.3,
                    response_mime_type="application/json",
                ),
            )
            return _extract_json_block(response.text or "{}")
        except Exception as exc:
            raise AIProviderError(f"Vision analysis failed: {exc}") from exc

    b64 = base64.b64encode(image_bytes).decode("ascii")
    headers = {
        "Authorization": f"Bearer {cfg['openai_api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["vision_model"],
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                ],
            },
        ],
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(f"{cfg['openai_base_url']}/chat/completions", headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(f"Vision API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        return _extract_json_block(data["choices"][0]["message"]["content"])


async def synthesize_speech_file(
    cfg: dict[str, Any],
    text: str,
    output_path: Path,
    voice: str = "alloy",
) -> tuple[bool, str]:
    """Generate MP3 audio on the server if OpenAI TTS is configured."""
    if not cfg["server_tts_configured"]:
        return False, "browser"

    headers = {
        "Authorization": f"Bearer {cfg['openai_api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["tts_model"],
        "voice": voice,
        "input": text[:4000],
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(f"{cfg['openai_base_url']}/audio/speech", headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(f"TTS generation failed ({resp.status_code}): {resp.text[:250]}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return True, "openai"


async def submit_external_video_job(
    cfg: dict[str, Any],
    title: str,
    duration_minutes: int,
    scenes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Submit a video rendering job to a configured external video service."""
    if not cfg["video_service_configured"]:
        return {
            "submitted": False,
            "status": "storyboard_ready_external_unconfigured",
            "message": (
                "Educational script, narration, subtitles, and interactive animated storyboard are ready. "
                "Configure VIDEO_PROVIDER, VIDEO_API_URL, and VIDEO_API_KEY in Settings -> AI Integrations to dispatch MP4 rendering."
            ),
        }

    headers = {
        "Authorization": f"Bearer {cfg['video_api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "provider": cfg["video_provider"],
        "title": title,
        "duration_minutes": duration_minutes,
        "scenes": scenes,
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(cfg["video_api_url"], headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIProviderError(f"Video service returned {resp.status_code}: {resp.text[:250]}")
        data = resp.json()
        return {
            "submitted": True,
            "status": data.get("status", "queued"),
            "job_id": str(data.get("id") or data.get("job_id") or ""),
            "video_url": str(data.get("video_url") or ""),
        }

