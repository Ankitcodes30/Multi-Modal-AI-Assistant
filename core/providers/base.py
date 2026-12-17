"""Base provider interface and shared fallback helpers."""

from abc import ABC, abstractmethod
import logging
import os
from typing import Iterator
from dotenv import load_dotenv
from config import MAX_OUTPUT_TOKENS, PROVIDER_ENV_KEYS, PROVIDER_MODELS

logger = logging.getLogger("percepta.providers")

RETRYABLE_CODES = (429, 404, 500, 503)
RETRYABLE_TOKENS = ("429", "404", "500", "503", "RESOURCE_EXHAUSTED", "NOT_FOUND", "UNAVAILABLE", "INTERNAL", "rate_limit", "timeout")


def is_retryable_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in RETRYABLE_CODES:
        return True
    msg = str(exc)
    return any(tok in msg for tok in RETRYABLE_TOKENS)


def friendly_error_message(exc: Exception, provider_label: str = "Provider") -> str:
    msg = str(exc)
    low = msg.lower()
    if "api_key" in low or "api key" in low or "authentication" in low or "401" in msg:
        return f"{provider_label} API key is missing or invalid. Check your .env file."
    if "429" in msg or "quota" in low or "resource_exhausted" in low or "rate_limit" in low:
        return f"{provider_label} quota or rate limit exceeded. Please try again shortly."
    if "503" in msg or "unavailable" in low:
        return f"{provider_label} service is temporarily busy. Please try again."
    if "404" in msg or "not_found" in low:
        return f"Selected {provider_label} model is unavailable."
    return f"{provider_label} could not complete the request. Please try again."


class Provider(ABC):
    name: str = ""
    capabilities: dict[str, bool] = {"vision": False, "audio": False, "files": True}

    def is_available(self) -> bool:
        load_dotenv(override=False)
        env_var = PROVIDER_ENV_KEYS.get(self.name, "")
        return bool(env_var and os.getenv(env_var, "").strip())

    def ordered_models(self, preferred_model: str | None) -> list[str]:
        models = list(PROVIDER_MODELS.get(self.name, []))
        if preferred_model and preferred_model in models:
            return [preferred_model] + [m for m in models if m != preferred_model]
        if preferred_model:
            return [preferred_model] + models
        return models

    @abstractmethod
    def stream(
        self,
        messages: list[dict],
        attachments: dict,
        model: str,
        temperature: float = 0.7,
        system_instruction: str = "",
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
    ) -> Iterator[dict]:
        """Yield normalized events: {'event': 'token'|'error'|'done', ...}."""
        raise NotImplementedError
