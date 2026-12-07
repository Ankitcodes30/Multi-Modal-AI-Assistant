# Percepta

Percepta is a multimodal AI assistant (text, vision, and voice) built with a FastAPI backend and a vanilla HTML/CSS/JS frontend.

## Setup on Windows

1. **Create and activate a virtual environment**
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```

2. **Install dependencies**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure API keys**
   Copy `.env.example` to `.env` and set keys for the providers you want to use:
   ```env
   GEMINI_API_KEY=your_key_here
   ANTHROPIC_API_KEY=
   OPENAI_API_KEY=
   PERCEPTA_SESSION_SECRET=change-this-to-a-random-string
   ```

4. **Run the server**
   ```powershell
   uvicorn server:app --reload
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

## Run Tests

```powershell
pytest
```

## Notes
- **OpenAI models:** Verify the OpenAI model names in `config.py` (`gpt-4o-mini`, `gpt-4o`) against your OpenAI account availability.
- **Share links (`/s/<id>`):** Share links work on localhost only unless tunnelled (e.g. via `cloudflared` or `ngrok`).
- **Voice input:** Recorded in the browser and encoded as 16-bit PCM WAV via Web Audio API so no `ffmpeg` installation is required on Windows.
