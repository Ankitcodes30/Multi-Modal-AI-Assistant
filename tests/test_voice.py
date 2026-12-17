"""Tests for voice utilities (strip_markdown, detect_tts_lang, text_to_speech_bytes)."""

import pytest
import core.voice as voice_mod


def test_detect_tts_lang():
    assert voice_mod.detect_tts_lang("Hello world", "auto") == "en"
    assert voice_mod.detect_tts_lang("नमस्ते दुनिया", "auto") == "hi"
    assert voice_mod.detect_tts_lang("Hello", "hi") == "hi"
    assert voice_mod.detect_tts_lang("नमस्ते", "en") == "en"


def test_strip_markdown():
    md = "# Heading\n**Bold** and `code` and [link](https://example.com)\n```python\nprint(1)\n```"
    cleaned = voice_mod.strip_markdown(md)
    assert "Heading" in cleaned
    assert "Bold" in cleaned
    assert "link" in cleaned
    assert "code block omitted" in cleaned
    assert "**" not in cleaned
    assert "`" not in cleaned


def test_text_to_speech_bytes_mocked_and_empty(monkeypatch):
    with pytest.raises(ValueError):
        voice_mod.text_to_speech_bytes("   ")

    class _DummyTTS:
        def __init__(self, text, lang, tld, slow):
            self.text = text
            self.lang = lang
            self.tld = tld

        def write_to_fp(self, buf):
            buf.write(b"FAKE_MP3_BYTES")

    monkeypatch.setattr(voice_mod, "gTTS", _DummyTTS)
    out = voice_mod.text_to_speech_bytes("**Hello**", lang="en", tld="co.in")
    assert out == b"FAKE_MP3_BYTES"
