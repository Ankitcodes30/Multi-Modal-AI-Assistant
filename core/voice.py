"""Voice utilities: markdown stripping, Devanagari detection, and gTTS synthesis."""

import io
import re
from gtts import gTTS

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
ALLOWED_TTS_LANGS = {"en", "hi", "bn", "te", "mr", "ta", "gu", "kn", "ml", "pa", "ur"}


def detect_tts_lang(text: str, reply_lang: str = "auto") -> str:
    """Follow reply_lang when explicit; when auto, detect Devanagari for 'hi' else 'en'."""
    if reply_lang in ALLOWED_TTS_LANGS:
        return reply_lang
    if text and DEVANAGARI_RE.search(text):
        return "hi"
    return "en"


def strip_markdown(text: str) -> str:
    """Remove markdown formatting so TTS reads clean prose."""
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", " code block omitted. ", text)
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"(\*\*|__|\*|_|~~)", "", cleaned)
    cleaned = re.sub(r"^\s*[-*+]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n{2,}", "\n", cleaned)
    return cleaned.strip()


ALLOWED_TLDS = {"com", "co.uk", "co.in", "com.au"}


def text_to_speech_bytes(text: str, lang: str = "en", tld: str = "com") -> bytes:
    """Convert text to spoken MP3 bytes using gTTS with selectable accent TLD."""
    clean_text = strip_markdown(text)
    if not clean_text:
        raise ValueError("No speakable text provided.")
    if len(clean_text) > 1500:
        clean_text = clean_text[:1500] + "..."

    tts_lang = lang if lang in ALLOWED_TTS_LANGS else "en"
    tts_tld = tld if (tts_lang == "en" and tld in ALLOWED_TLDS) else "com"
    buf = io.BytesIO()
    tts = gTTS(text=clean_text, lang=tts_lang, tld=tts_tld, slow=False)
    tts.write_to_fp(buf)
    return buf.getvalue()
