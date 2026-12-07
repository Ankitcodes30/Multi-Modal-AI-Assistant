"""Voice utilities: markdown stripping and gTTS synthesis returning MP3 bytes."""

import io
import re
from gtts import gTTS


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


def text_to_speech_bytes(text: str, lang: str = "en") -> bytes:
    """Convert text to spoken MP3 bytes using gTTS."""
    clean_text = strip_markdown(text)
    if not clean_text:
        raise ValueError("No speakable text provided.")
    if len(clean_text) > 1500:
        clean_text = clean_text[:1500] + "..."

    tts_lang = lang if lang in ("en", "hi") else "en"
    buf = io.BytesIO()
    tts = gTTS(text=clean_text, lang=tts_lang, slow=False)
    tts.write_to_fp(buf)
    return buf.getvalue()
