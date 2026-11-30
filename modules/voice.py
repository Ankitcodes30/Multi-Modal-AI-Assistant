"""
Voice Module (Assigned to: Member 3)
Responsibility:
- Speech to Text (STT): Capture user voice from mic or audio upload
- Text to Speech (TTS): Convert assistant response into spoken audio via gTTS
- Audio stream formatting and temporary file management
"""
import os
import io
import tempfile
from gtts import gTTS

def text_to_speech(text: str, lang: str = "en") -> str:
    """
    Converts text to an audio mp3 file using Google Text-to-Speech (gTTS)
    and returns the local file path for playback in Streamlit.
    """
    if not text or not text.strip():
        return None
    try:
        # Strip code blocks or long markdown markers for cleaner spoken output if needed
        clean_text = text.replace("```", "").replace("**", "").replace("##", "")
        # Truncate if response is excessively long for speech (e.g. max 1500 chars)
        if len(clean_text) > 1500:
            clean_text = clean_text[:1500] + "... and more."

        tts = gTTS(text=clean_text, lang=lang, slow=False)
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
        tts.save(temp_file.name)
        return temp_file.name
    except Exception as e:
        print(f"TTS Synthesis Error: {e}")
        return None

def read_audio_bytes(audio_file) -> bytes:
    """
    Reads an uploaded or recorded audio buffer (WAV/MP3) and returns raw bytes.
    Can be passed directly into Gemini's multimodal audio input pipeline.
    """
    if audio_file is None:
        return None
    try:
        if hasattr(audio_file, "read"):
            return audio_file.read()
        elif isinstance(audio_file, (bytes, bytearray)):
            return bytes(audio_file)
        elif isinstance(audio_file, str) and os.path.exists(audio_file):
            with open(audio_file, "rb") as f:
                return f.read()
    except Exception as e:
        print(f"Audio Read Error: {e}")
        return None
