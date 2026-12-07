# Percepta

Percepta is a multimodal assistant for text, vision, and voice built with FastAPI and vanilla HTML/CSS/JS.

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

3. **Configure `.env`**
   Copy `.env.example` to `.env` and set your keys:
   ```env
   GEMINI_API_KEY=your_gemini_key_here
   ANTHROPIC_API_KEY=
   OPENAI_API_KEY=
   GOOGLE_CLIENT_ID=
   GOOGLE_CLIENT_SECRET=
   SESSION_SECRET=change-this-to-a-random-string
   ```

4. **Run the server**
   ```powershell
   uvicorn server:app --reload
   ```
   Open [http://localhost:8000](http://localhost:8000).

## Google OAuth Setup

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Go to **APIs & Services -> OAuth consent screen**, configure the app (External), and add test users if in Testing mode.
3. Go to **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID** (Web application).
4. Add Authorized redirect URI:
   - `http://localhost:8000/auth/google/callback`
5. Copy the **Client ID** and **Client Secret** into `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, along with a random `SESSION_SECRET`.

## Run Tests

```powershell
pytest
```

## Notes
- **OpenAI models:** Verify the OpenAI model names in `config.py` (`gpt-4o-mini`, `gpt-4o`) against your OpenAI account availability.
- **Share links (`/s/<id>`):** Share links work on localhost only unless tunnelled (e.g. via `cloudflared` or `ngrok`).
- **Voice input:** Recorded in the browser and encoded as 16-bit PCM WAV via Web Audio API so no `ffmpeg` installation is required on Windows.
