"""Validated JSON generation helper using the configured Gemini provider."""

import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from config import DEFAULT_MODEL
from core.providers import get_provider

T = TypeVar("T", bound=BaseModel)


def _strip_fences(raw: str) -> str:
    cleaned = (raw or "").strip()
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL).strip()


def generate_validated_json(
    prompt: str,
    schema_cls: Type[T],
    timeout_seconds: int = 90,
    gemini_provider=None,
) -> T:
    """Call Gemini for JSON output, validate with Pydantic, retry once on invalid JSON."""
    prov = gemini_provider or get_provider("gemini")
    if not prov or not prov.is_available():
        raise ValueError("Gemini API key is not configured.")

    from google.genai import types

    client = prov._get_client()
    last_err = "Invalid response from AI."
    current_prompt = prompt

    for attempt in range(2):
        try:
            resp = client.models.generate_content(
                model=DEFAULT_MODEL,
                contents=current_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    http_options={"timeout": timeout_seconds * 1000},
                ),
            )
            raw = _strip_fences(getattr(resp, "text", "") or "")
            data = json.loads(raw)
            return schema_cls.model_validate(data)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_err = "AI returned invalid structured data."
            if attempt == 0:
                current_prompt = (
                    f"{prompt}\n\nIMPORTANT: Your previous output was invalid JSON ({type(exc).__name__}). "
                    "Return ONLY valid JSON matching the exact schema."
                )
                continue
        except Exception:
            last_err = "AI generation timed out or failed. Please try again."
            break

    raise ValueError(last_err)
