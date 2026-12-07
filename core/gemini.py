"""Gemini multimodal streaming layer with MODEL_CHAIN fallback."""

import json
import os
import time
from typing import Iterator, Optional
from dotenv import load_dotenv
from google import genai
from google.genai import types
from core.personas import get_system_instruction

load_dotenv()

MODEL_CHAIN: list[str] = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.1-flash-lite",
]

RETRYABLE_CODES = (429, 404, 503)
RETRYABLE_TOKENS = ("429", "404", "503", "RESOURCE_EXHAUSTED", "NOT_FOUND", "UNAVAILABLE")


def is_api_key_loaded() -> bool:
    """Return True if GEMINI_API_KEY is present in the environment."""
    load_dotenv(override=False)
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def get_client() -> genai.Client:
    """Create a Gemini client from the environment API key."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in .env file.")
    return genai.Client(api_key=api_key)


def build_multimodal_contents(
    prompt: str,
    image_bytes: Optional[bytes] = None,
    audio_bytes: Optional[bytes] = None,
) -> list:
    """Assemble multimodal payload: optional JPEG image, optional WAV audio, and text."""
    contents: list = []
    if image_bytes:
        contents.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
    if audio_bytes:
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"))
    contents.append(prompt.strip() or "Analyze the provided input.")
    return contents


def _is_retryable_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in RETRYABLE_CODES:
        return True
    msg = str(exc)
    return any(tok in msg for tok in RETRYABLE_TOKENS)


def _friendly_error_message(exc: Exception) -> str:
    msg = str(exc)
    if "Missing GEMINI_API_KEY" in msg or "API_KEY_INVALID" in msg or "API key" in msg:
        return "Gemini API key is missing or invalid. Check your .env file."
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        return "Rate limit or quota reached. Please wait a moment and try again."
    if "503" in msg or "UNAVAILABLE" in msg:
        return "Gemini models are temporarily busy. Please try again."
    if "404" in msg or "NOT_FOUND" in msg:
        return "Selected model is unavailable right now."
    return "Unable to generate a response right now. Please try again."


def _ordered_models(preferred_model: Optional[str]) -> list[str]:
    if preferred_model and preferred_model in MODEL_CHAIN:
        return [preferred_model] + [m for m in MODEL_CHAIN if m != preferred_model]
    if preferred_model:
        return [preferred_model] + MODEL_CHAIN
    return list(MODEL_CHAIN)


def format_sse(event: str, data: dict) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def stream_multimodal_response(
    prompt: str,
    persona: str = "General",
    preferred_model: Optional[str] = None,
    temperature: float = 0.7,
    image_bytes: Optional[bytes] = None,
    audio_bytes: Optional[bytes] = None,
    client: Optional[genai.Client] = None,
) -> Iterator[str]:
    """Stream tokens via SSE with automatic MODEL_CHAIN fallback on 429/404/503."""
    try:
        active_client = client or get_client()
    except Exception as exc:
        yield format_sse("error", {"message": _friendly_error_message(exc)})
        yield format_sse("done", {})
        return

    contents = build_multimodal_contents(prompt, image_bytes=image_bytes, audio_bytes=audio_bytes)
    config = types.GenerateContentConfig(
        system_instruction=get_system_instruction(persona),
        temperature=temperature,
    )
    models_to_try = _ordered_models(preferred_model)
    primary_model = models_to_try[0]
    last_error: Optional[Exception] = None

    for model_name in models_to_try:
        start_ts = time.perf_counter()
        emitted_any = False
        try:
            stream = active_client.models.generate_content_stream(
                model=model_name,
                contents=contents,
                config=config,
            )
            for chunk in stream:
                text = getattr(chunk, "text", None)
                if text:
                    emitted_any = True
                    yield format_sse("token", {"text": text})

            latency_ms = int((time.perf_counter() - start_ts) * 1000)
            yield format_sse(
                "meta",
                {
                    "model": model_name,
                    "latency_ms": latency_ms,
                    "fallback": model_name != primary_model,
                },
            )
            yield format_sse("done", {})
            return
        except Exception as exc:
            last_error = exc
            if not emitted_any and _is_retryable_error(exc):
                continue
            yield format_sse("error", {"message": _friendly_error_message(exc)})
            yield format_sse("done", {})
            return

    yield format_sse(
        "error",
        {"message": _friendly_error_message(last_error or RuntimeError("All models failed"))},
    )
    yield format_sse("done", {})
