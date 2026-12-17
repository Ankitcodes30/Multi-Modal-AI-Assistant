"""Google Gemini provider with streaming and same-provider fallback."""

import base64
import os
import time
from typing import Iterator
from google import genai
from google.genai import types
from config import IMAGE_GEN_MODELS, MAX_OUTPUT_TOKENS, PROVIDER_ENV_KEYS
from core.providers.base import Provider, friendly_error_message, is_retryable_error, logger


class GeminiProvider(Provider):
    name = "gemini"
    capabilities = {"vision": True, "audio": True, "files": True}
    _cached_client = None
    _cached_key = ""

    def _get_client(self, client_override=None):
        if client_override is not None:
            return client_override
        api_key = os.getenv(PROVIDER_ENV_KEYS["gemini"], "").strip()
        if not api_key:
            raise ValueError("Missing GEMINI_API_KEY in .env.")
        if self._cached_client is None or self._cached_key != api_key:
            self._cached_client = genai.Client(api_key=api_key)
            self._cached_key = api_key
        return self._cached_client

    def _build_contents(self, messages: list[dict], attachments: dict) -> list[types.Content]:
        contents: list[types.Content] = []
        history = messages[:-1] if len(messages) > 1 else []
        latest = messages[-1] if messages else {"role": "user", "content": ""}

        for msg in history:
            role = "model" if msg.get("role") == "model" else "user"
            text = msg.get("content", "")
            if text:
                contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))

        latest_parts: list[types.Part] = []
        for img_bytes in attachments.get("images", []):
            latest_parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))

        if not attachments.get("images") and attachments.get("recent_image_b64"):
            raw = base64.b64decode(attachments["recent_image_b64"])
            latest_parts.append(types.Part.from_bytes(data=raw, mime_type="image/jpeg"))

        for aud_bytes in attachments.get("audios", []):
            latest_parts.append(types.Part.from_bytes(data=aud_bytes, mime_type="audio/wav"))

        prompt_text = latest.get("content") or "Analyze the provided input."
        latest_parts.append(types.Part.from_text(text=prompt_text))
        contents.append(types.Content(role="user", parts=latest_parts))
        return contents

    def transcribe_audio(self, audio_bytes: bytes, client_override=None) -> str:
        """Transcribe WAV audio using Gemini when another provider lacks audio capability."""
        client = self._get_client(client_override)
        part = types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav")
        prompt = types.Part.from_text(text="Transcribe this audio verbatim. Output only the transcript.")
        for model_name in self.ordered_models(None):
            try:
                res = client.models.generate_content(model=model_name, contents=[part, prompt])
                return (res.text or "").strip()
            except Exception as exc:
                if is_retryable_error(exc):
                    continue
                raise
        raise RuntimeError("Unable to transcribe audio.")

    def generate_image(self, prompt: str, client_override=None) -> tuple[bytes, str, str]:
        """Generate an image from text prompt using Gemini image models. Returns (bytes, mime, caption)."""
        client = self._get_client(client_override)
        last_exc = None
        for model_name in IMAGE_GEN_MODELS.get("gemini", []):
            try:
                res = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
                )
                candidates = getattr(res, "candidates", None) or []
                parts = getattr(candidates[0].content, "parts", []) if candidates else []
                caption_parts = []
                for p in parts:
                    inline = getattr(p, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        mime = getattr(inline, "mime_type", None) or "image/png"
                        return inline.data, mime, "\n".join(caption_parts).strip()
                    if getattr(p, "text", None):
                        caption_parts.append(p.text)
            except Exception as exc:
                last_exc = exc
                if is_retryable_error(exc):
                    continue
                raise
        raise last_exc or RuntimeError("Image generation is unavailable right now.")

    def stream(
        self,
        messages: list[dict],
        attachments: dict,
        model: str,
        temperature: float = 0.7,
        system_instruction: str = "",
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
        client_override=None,
    ) -> Iterator[dict]:
        try:
            client = self._get_client(client_override)
        except Exception as exc:
            yield {"event": "error", "message": friendly_error_message(exc, "Gemini")}
            return

        contents = self._build_contents(messages, attachments)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            http_options={"timeout": 30000},
        )

        for model_name in self.ordered_models(model):
            start_ts = time.perf_counter()
            emitted_any = False
            finish_reason = None
            try:
                stream_resp = client.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                for chunk in stream_resp:
                    candidates = getattr(chunk, "candidates", None) or []
                    if candidates and getattr(candidates[0], "finish_reason", None):
                        finish_reason = str(candidates[0].finish_reason)
                    text = getattr(chunk, "text", None)
                    if text:
                        emitted_any = True
                        yield {"event": "token", "text": text}

                latency_ms = int((time.perf_counter() - start_ts) * 1000)
                logger.info(
                    "provider=gemini model=%s latency_ms=%d finish_reason=%s",
                    model_name,
                    latency_ms,
                    finish_reason,
                )
                yield {"event": "done"}
                return
            except Exception as exc:
                logger.warning("provider=gemini model=%s error=%s", model_name, type(exc).__name__)
                if not emitted_any and is_retryable_error(exc):
                    continue
                yield {"event": "error", "message": friendly_error_message(exc, "Gemini")}
                return

        yield {"event": "error", "message": "All Gemini models are currently unavailable."}
