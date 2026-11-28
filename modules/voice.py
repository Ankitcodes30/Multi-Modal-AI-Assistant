"""
Voice Module (Assigned to: Member 3)
Responsibility:
- Speech to Text (STT): Listen to user voice
- Text to Speech (TTS): Convert assistant response into audio
"""
import os
from gtts import gTTS
import tempfile

def text_to_speech(text: str) -> str:
    """
    Converts text to an audio mp3 file and returns the file path.
    """
    try:
        tts = gTTS(text=text, lang='en', slow=False)
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
        tts.save(temp_file.name)
        return temp_file.name
    except Exception as e:
        print(f"TTS Error: {e}")
        return None
