"""Centralized application configuration and constants for Percepta."""

import logging
import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "Percepta"
APP_VERSION = "1.1.0"
ISSUE_REPORT_EMAIL = os.getenv("PERCEPTA_SUPPORT_EMAIL", "support@percepta.local")

MAX_OUTPUT_TOKENS = 2048
DEFAULT_TOKEN_LIMIT = int(os.getenv("PERCEPTA_TOKEN_LIMIT", "100000"))
PLAN_LIMITS: dict[str, dict[str, int]] = {
    "free": {"monthly_tokens": 100000, "study_packs_per_day": 3},
    "pro": {"monthly_tokens": 2000000, "study_packs_per_day": 50},
}
PRO_PRICE_INR = int(os.getenv("PRO_PRICE_INR", "99"))
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB per file
MAX_ATTACHMENTS = 5
MAX_HISTORY_TURNS = 10
RECENT_IMAGE_TURNS = 2

ALLOWED_FILE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt", ".docx", ".csv", ".wav", ".mp3", ".webm"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".docx", ".csv"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".webm"}

PROVIDER_MODELS: dict[str, list[str]] = {
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.1-flash-lite",
    ],
    "anthropic": [
        "claude-sonnet-5-5",
        "claude-haiku-5-5",
        "claude-opus-5-5",
    ],
    "openai": [
        "gpt-4o-mini",
        "gpt-4o",
    ],
}

PROVIDER_ENV_KEYS: dict[str, str] = {
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}

PROVIDER_LABELS: dict[str, str] = {
    "gemini": "Gemini",
    "anthropic": "Anthropic",
    "openai": "OpenAI",
}

DEFAULT_PROVIDER = "gemini"
DEFAULT_MODEL = PROVIDER_MODELS["gemini"][0]

IMAGE_GEN_MODELS: dict[str, list[str]] = {
    "gemini": [
        "gemini-3.1-flash-image",
        "gemini-3.1-flash-lite-image",
        "gemini-2.5-flash-image",
    ],
    "openai": [
        "gpt-image-1",
        "dall-e-3",
    ],
}

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("PERCEPTA_DATA_DIR", str(BASE_DIR / "data")))
UPLOADS_DIR = DATA_DIR / "uploads"

DATABASE_URL = os.getenv("PERCEPTA_DB_URL", "sqlite:///./percepta.db")
APP_HOST = os.getenv("PERCEPTA_HOST", os.getenv("HOST", "127.0.0.1")).strip().lower()
_raw_session_secret = (os.getenv("SESSION_SECRET") or os.getenv("PERCEPTA_SESSION_SECRET") or "").strip()
if _raw_session_secret:
    SESSION_SECRET = _raw_session_secret
elif APP_HOST not in ("localhost", "127.0.0.1"):
    raise RuntimeError("SESSION_SECRET must be set when running outside localhost/127.0.0.1.")
else:
    SESSION_SECRET = secrets.token_urlsafe(32)
    logging.getLogger("percepta").warning("SESSION_SECRET is not set; generated a temporary secret for local dev.")
SESSION_COOKIE_NAME = "percepta_session"
SESSION_EXPIRY_DAYS = 30

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
