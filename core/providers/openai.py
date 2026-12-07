"""OpenAI provider with streaming and same-provider fallback."""

import base64
import os
import time
from typing import Iterator
from openai import OpenAI
from config import MAX_OUTPUT_TOKENS, PROVIDER_ENV_KEYS
from core.providers.base import Provider, friendly_error_message, is_retryable_error, logger


class OpenAIProvider(Provider):
    name = "openai"
    capabilities = {"vision": True, "audio": False, "files": True}

    def _get_client(self, client_override=None):
        if client_override is not None:
            return client_override
        api_key = os.getenv(PROVIDER_ENV_KEYS["openai"], "").strip()
        if not api_key:
            raise ValueError("Missing OPENAI_API_KEY in .env.")
        return OpenAI(api_key=api_key)

    def _build_messages(self, messages: list[dict], attachments: dict, system_instruction: str) -> list[dict]:
        api_messages: list[dict] = []
        if system_instruction:
            api_messages.append({"role": "system", "content": system_instruction})

        history = messages[:-1] if len(messages) > 1 else []
        latest = messages[-1] if messages else {"role": "user", "content": ""}

        for msg in history:
            role = "assistant" if msg.get("role") == "model" else "user"
            api_messages.append({"role": role, "content": msg.get("content", "")})

        parts: list[dict] = [{"type": "text", "text": latest.get("content") or "Analyze the provided input."}]
        images = attachments.get("images", [])
        if images:
            for img_bytes in images:
                b64 = base64.b64encode(img_bytes).decode("ascii")
                parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        elif attachments.get("recent_image_b64"):
            parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{attachments['recent_image_b64']}"},
            })

        api_messages.append({"role": "user", "content": parts})
        return api_messages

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
            yield {"event": "error", "message": friendly_error_message(exc, "OpenAI")}
            return

        api_messages = self._build_messages(messages, attachments, system_instruction)
        for model_name in self.ordered_models(model):
            start_ts = time.perf_counter()
            emitted_any = False
            finish_reason = None
            try:
                stream_resp = client.chat.completions.create(
                    model=model_name,
                    messages=api_messages,
                    temperature=temperature,
                    max_tokens=max_output_tokens,
                    stream=True,
                )
                for chunk in stream_resp:
                    choices = getattr(chunk, "choices", None) or []
                    if choices:
                        if getattr(choices[0], "finish_reason", None):
                            finish_reason = choices[0].finish_reason
                        delta = getattr(choices[0], "delta", None)
                        text = getattr(delta, "content", None) if delta else None
                        if text:
                            emitted_any = True
                            yield {"event": "token", "text": text}

                latency_ms = int((time.perf_counter() - start_ts) * 1000)
                logger.info(
                    "provider=openai model=%s latency_ms=%d finish_reason=%s",
                    model_name,
                    latency_ms,
                    finish_reason,
                )
                yield {"event": "done"}
                return
            except Exception as exc:
                logger.warning("provider=openai model=%s error=%s", model_name, type(exc).__name__)
                if not emitted_any and is_retryable_error(exc):
                    continue
                yield {"event": "error", "message": friendly_error_message(exc, "OpenAI")}
                return

        yield {"event": "error", "message": "All OpenAI models are currently unavailable."}
