"""Thin Gemini REST client. The key comes from settings (GEMINI_API_KEY in .env) and is sent
only in the x-goog-api-key header from the server; it is never logged or returned to clients."""
import base64
import json
import logging

import httpx

from .config import settings

log = logging.getLogger("momsafe.gemini")
BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    """Raised for any Gemini failure. Messages are safe to show to users (no secrets)."""


class GeminiNotConfigured(GeminiError):
    pass


def is_configured() -> bool:
    return bool(settings.gemini_api_key.strip())


def _post(payload: dict) -> dict:
    if not is_configured():
        raise GeminiNotConfigured("AI is not configured on the server (GEMINI_API_KEY is missing).")
    try:
        r = httpx.post(f"{BASE}/{settings.gemini_model}:generateContent", json=payload, timeout=settings.gemini_timeout_seconds,
                       headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"})
    except httpx.HTTPError as e:
        log.warning("Gemini network error: %s", type(e).__name__)
        raise GeminiError("The AI service could not be reached. Please try again.") from None
    if r.status_code in (400, 401, 403):
        log.error("Gemini rejected request: %s", r.status_code)
        raise GeminiError("The AI service rejected the request. Check the server's GEMINI_API_KEY and model settings.")
    if r.status_code == 429:
        raise GeminiError("The AI service is busy (rate limit). Please try again shortly.")
    if r.status_code >= 400:
        raise GeminiError("The AI service had an error. Please try again.")
    return r.json()


def _extract_text(data: dict) -> str:
    try:
        cand = data["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"]).strip()
    except (KeyError, IndexError, TypeError):
        block = (data.get("promptFeedback") or {}).get("blockReason")
        raise GeminiError("The AI could not answer this request." + (" (blocked by safety filters)" if block else "")) from None
    if not text:
        raise GeminiError("The AI returned an empty answer.")
    return text


def _parse_json_reply(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        raise GeminiError("The AI returned an unreadable answer. Please try again.") from None
    if not isinstance(out, dict):
        raise GeminiError("The AI returned an unexpected format.")
    return out


def generate(prompt: str, system: str, *, json_mode: bool = False, temperature: float = 0.2) -> str:
    cfg: dict = {"temperature": temperature, "maxOutputTokens": 2048}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    data = _post({"system_instruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                  "generationConfig": cfg})
    return _extract_text(data)


def generate_json(prompt: str, system: str) -> dict:
    return _parse_json_reply(generate(prompt, system, json_mode=True, temperature=0.1))


def generate_json_with_file(prompt: str, system: str, file_bytes: bytes, mime_type: str) -> dict:
    """Send an image or PDF bytes to Gemini multimodal generateContent for OCR + structured analysis."""
    b64 = base64.b64encode(file_bytes).decode("ascii")
    cfg = {"temperature": 0.1, "maxOutputTokens": 4096, "responseMimeType": "application/json"}
    parts = [{"text": prompt}, {"inlineData": {"mimeType": mime_type, "data": b64}}]
    data = _post({"system_instruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}],
                  "generationConfig": cfg})
    return _parse_json_reply(_extract_text(data))
