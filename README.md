# Percepta

Percepta is a full-stack **Multi-Modal AI Assistant & Collaborative Workspace** supporting **Text, Vision (Images), Voice, and Documents**, built with **FastAPI**, **SQLAlchemy (SQLite + FTS5)**, and **vanilla HTML/CSS/JS**.

## Implemented Features

- **Multi-Provider AI Chat (SSE Streaming):**
  - Switch seamlessly between **Google Gemini**, **OpenAI**, and **Anthropic** models (`config.py`, `core/providers/`).
  - **Focus Auto-Router (`core/router.py`):** Automatically detects prompt intent (`Study`, `Code`, `Read image`, `Tutor`, or `General`) and applies domain-specific system instructions (`core/personas.py`).
- **Vision & Image Preprocessing (`core/vision.py`):**
  - Upload images (`PNG`, `JPG`, `WEBP`, `GIF`) or capture via webcam.
  - Client-side **Image Tools Drawer** backed by **OpenCV** & **Pillow** for grayscale, Canny edge detection, brightness, contrast, and image metadata inspection.
- **Image Generation & Diagram Rendering (`server.py`):**
  - Prompt refinement via Gemini $\rightarrow$ Gemini image generation $\rightarrow$ Hugging Face (`FLUX.1-schnell` via `HF_TOKEN`) $\rightarrow$ free Pollinations fallback.
  - Automatic crisp **Flowchart / Diagram PNG rendering** when diagram intent is detected.
  - Generated images and prompts persist in SQLite across reloads.
- **Voice Input & Output (`core/voice.py`):**
  - Browser-native **Web Audio API** recording encoded as 16-bit PCM WAV (no `ffmpeg` required on Windows) + Gemini audio transcription (`/api/audio/transcribe`).
  - **gTTS** text-to-speech playback with automatic English/Hindi (Devanagari) detection and markdown stripping.
- **Document Processing (`core/files.py`):**
  - Extract text from **PDF**, **DOCX**, **TXT**, and **CSV** files (up to 10 MB per file, max 5 attachments per message).
- **YouTube Question & Topic Navigator (`core/youtube.py`):**
  - Paste any educational YouTube lecture URL and search by **Question Number** (e.g., `Question 30`, `Q5`) or **Topic** (e.g., `Binary Search`).
  - Fetches video transcripts via `youtube-transcript-api` (with persistent disk caching in `data/yt_cache/`), builds a chronological question index using Gemini, and jumps the embedded YouTube player directly to the matching timestamp.
- **ChatGPT-Style Projects & Team Collaboration:**
  - Dedicated **Project Hub** workspace with custom instructions, attached reference files (add/delete), project chat list, and direct chat creation from the composer.
  - Move existing chats into or out of projects from the chat context menu (`PATCH /api/chats/{chat_id}`).
  - Invite collaborators by email with `read` or `write` roles (`ProjectMember`).
- **Authentication, Search & Sharing:**
  - Email/password signup & login (`bcrypt`), **Google OAuth 2.0** (`authlib`), HTTP-only session cookies, CSRF protection, and per-user token budget tracking.
  - **SQLite FTS5** full-text chat & message search (`/api/search`).
  - Read-only shareable chat links (`/s/<id>`) with markdown & syntax highlighting, plus account JSON export and guest chat import.
- **Bilingual UI (`static/i18n/`):**
  - English (`en.json`) and Hindi (`hi.json`) interface support with dark/light themes.

## Project Structure

```text
Multi-Modal_AI_Assistant/
├── config.py                 # App constants, provider/model lists, limits
├── server.py                 # FastAPI app, routes, SSE streaming, image gen
├── requirements.txt          # Python dependencies
├── .env.example              # Environment variable template
├── core/
│   ├── auth.py               # Password hashing, sessions, CSRF, Google OAuth
│   ├── db.py                 # SQLAlchemy engine & FTS5 setup
│   ├── files.py              # PDF/DOCX/TXT/CSV text extraction
│   ├── history.py            # Conversation history windowing
│   ├── models.py             # ORM models (User, Chat, Message, Project, etc.)
│   ├── personas.py           # Focus system instructions & reply language
│   ├── router.py             # Focus auto-router
│   ├── vision.py             # OpenCV & Pillow image transforms/metadata
│   ├── voice.py              # Markdown stripping & gTTS synthesis
│   ├── youtube.py            # YouTube transcript & AI question/topic navigator
│   └── providers/            # Gemini, OpenAI, Anthropic provider adapters
├── static/
│   ├── index.html            # Main SPA layout & modals
│   ├── app.js                # Frontend state, SSE client, UI handlers
│   ├── styles.css            # Dark/light theme styles
│   └── i18n/                 # en.json, hi.json translations
└── tests/                    # Pytest unit & API tests
```

## Setup on Windows

1. **Clone the repository**
   ```powershell
   git clone https://github.com/Ankitcodes30/Multi-Modal_AI_Assistant.git
   cd Multi-Modal_AI_Assistant
   ```

2. **Create and activate a virtual environment**
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```

3. **Install dependencies**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Configure `.env`**
   Copy `.env.example` to `.env` and set your keys:
   ```env
   GEMINI_API_KEY=your_gemini_key_here
   ANTHROPIC_API_KEY=
   OPENAI_API_KEY=
   HF_TOKEN=
   GOOGLE_CLIENT_ID=
   GOOGLE_CLIENT_SECRET=
   SESSION_SECRET=change-this-to-a-random-string
   ```
   > At minimum, set `GEMINI_API_KEY` for chat, audio transcription, and prompt refinement. `HF_TOKEN` is optional (used for Hugging Face `FLUX.1-schnell` image generation before falling back to Pollinations).

5. **Run the server**
   ```powershell
   uvicorn server:app --reload
   ```
   Open [http://localhost:8000](http://localhost:8000).

## Google OAuth Setup (Optional)

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Go to **APIs & Services -> OAuth consent screen**, configure the app (External), and add test users if in Testing mode.
3. Go to **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID** (Web application).
4. Add Authorized redirect URI:
   - `http://localhost:8000/auth/google/callback`
5. Copy the **Client ID** and **Client Secret** into `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, along with a random `SESSION_SECRET`.

## Running Tests

Run the test suite from the project root using the virtual environment Python:

```powershell
python -m pytest
```

And check frontend JavaScript syntax (if Node.js is installed):

```powershell
node --check static/app.js
```

## Notes for Collaborators

- **Test coverage:** Unit and API tests currently cover files, history, auth/isolation/FTS5/i18n (`test_patch2.py`), projects (`test_projects.py`), providers, router, and vision. Voice (`core/voice.py`) and live external LLM API streaming should be verified manually with valid `.env` keys.
- **OpenAI models:** Verify the OpenAI model names in `config.py` (`gpt-4o-mini`, `gpt-4o`) against your OpenAI account availability.
- **Share links (`/s/<id>`):** Work on localhost only unless tunneled (e.g., via `cloudflared` or `ngrok`) or deployed.
- **Database:** `percepta.db` and `data/` are created automatically at runtime and excluded from Git via `.gitignore`.
