"""Anthropic Claude provider with streaming and same-provider fallback."""

import base64
import os
import time
from typing import Iterator
import anthropic
from config import MAX_OUTPUT_TOKENS, PROVIDER_ENV_KEYS
from core.providers.base import Provider, friendly_error_message, is_retryable_error, logger


class AnthropicProvider(Provider):
    name = "anthropic"
    capabilities = {"vision": True, "audio": False, "files": True}

    def _get_client(self, client_override=None):
        if client_override is not None:
            return client_override
        api_key = os.getenv(PROVIDER_ENV_KEYS["anthropic"], "").strip()
        if not api_key:
            raise ValueError("Missing ANTHROPIC_API_KEY in .env.")
        return anthropic.Anthropic(api_key=api_key)

    def _build_messages(self, messages: list[dict], attachments: dict) -> list[dict]:
        api_messages: list[dict] = []
        history = messages[:-1] if len(messages) > 1 else []
        latest = messages[-1] if messages else {"role": "user", "content": ""}

        for msg in history:
            role = "assistant" if msg.get("role") == "model" else "user"
            api_messages.append({"role": role, "content": msg.get("content", "")})

        blocks: list[dict] = []
        images = attachments.get("images", [])
        if images:
            for img_bytes in images:
                blocks.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": base64.b64encode(img_bytes).decode("ascii"),
                    },
                })
        elif attachments.get("recent_image_b64"):
            blocks.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": attachments["recent_image_b64"],
                },
            })

        blocks.append({"type": "text", "text": latest.get("content") or "Analyze the provided input."})
        api_messages.append({"role": "user", "content": blocks})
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
            yield {"event": "error", "message": friendly_error_message(exc, "Anthropic")}
            return

        api_messages = self._build_messages(messages, attachments)
        for model_name in self.ordered_models(model):
            start_ts = time.perf_counter()
            emitted_any = False
            try:
                with client.messages.stream(
                    model=model_name,
                    max_tokens=max_output_tokens,
                    temperature=temperature,
                    system=system_instruction or "",
                    messages=api_messages,
                ) as stream_resp:
                    for text in stream_resp.text_stream:
                        if text:
                            emitted_any = True
                            yield {"event": "token", "text": text}
                    final_msg = stream_resp.get_final_message()
                    finish_reason = getattr(final_msg, "stop_reason", None)

                latency_ms = int((time.perf_counter() - start_ts) * 1000)
                logger.info(
                    "provider=anthropic model=%s latency_ms=%d finish_reason=%s",
                    model_name,
                    latency_ms,
                    finish_reason,
                )
                yield {"event": "done"}
                return
            except Exception as exc:
                logger.warning("provider=anthropic model=%s error=%s", model_name, type(exc).__name__)
                if not emitted_any and is_retryable_error(exc):
                    continue
                yield {"event": "error", "message": friendly_error_message(exc, "Anthropic")}
                return

        yield {"event": "error", "message": "All Anthropic models are currently unavailable."}
