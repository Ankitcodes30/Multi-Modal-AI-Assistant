# Multimodal AI Assistant (Voice + Vision + Text)

FastAPI + vanilla HTML/CSS/JS multimodal assistant powered by Google Gemini, Pillow/OpenCV, and gTTS.

## Project Structure

- `server.py` — FastAPI application, SSE streaming chat endpoint, image preview, and TTS endpoints
- `core/gemini.py` — Multimodal payload builder, `MODEL_CHAIN` fallback, and SSE token streaming
- `core/personas.py` — System instructions and quick-action prompts per mode
- `core/vision.py` — Raw-byte image processing (grayscale, Canny edge detection, brightness, contrast, metadata)
- `core/voice.py` — Markdown stripping and gTTS MP3 synthesis
- `static/` — Single-screen frontend (`index.html`, `styles.css`, `app.js`, and local `vendor/` assets)
- `tests/` — Pytest suite for vision processing and model fallback logic

## Setup & Run on Windows

1. **Create and activate a virtual environment**
   ```powershell
   python -m venv venv
   .\venv\Scripts\activate
   ```

2. **Install dependencies**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure your API key**
   Copy `.env.example` to `.env` and add your Gemini API key:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```

4. **Start the server**
   ```powershell
   uvicorn server:app --reload
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

## Run Tests

```powershell
pytest
```
