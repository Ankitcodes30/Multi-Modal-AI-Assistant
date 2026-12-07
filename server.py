"""FastAPI server for Percepta."""

import base64
import html
import json
import secrets
from pathlib import Path
from typing import Optional
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import (
    APP_NAME,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    MAX_ATTACHMENTS,
    MAX_FILE_BYTES,
    MAX_OUTPUT_TOKENS,
    PROVIDER_LABELS,
    PROVIDER_MODELS,
)
from core.auth import (
    clear_session_cookie,
    get_current_user,
    hash_password,
    set_session_cookie,
    verify_password,
)
from core.db import get_db, init_db
from core.files import extract_text_from_file
from core.history import build_history
from core.models import Chat, Message, Project, ProjectFile, Share, User
from core.personas import FOCUS_OPTIONS, SUGGESTION_CARDS, get_system_instruction
from core.providers import PROVIDERS, get_provider
from core.router import route_focus
from core.vision import extract_image_metadata, process_image
from core.voice import text_to_speech_bytes

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

init_db()
app = FastAPI(title=APP_NAME)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"message": "An unexpected error occurred."})


class TTSRequest(BaseModel):
    text: str
    lang: str = "en"


class SignupRequest(BaseModel):
    email: str
    name: str = ""
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class ChatCreateRequest(BaseModel):
    id: Optional[str] = None
    title: str = "New chat"
    focus: str = "Auto"
    project_id: Optional[int] = None


class ChatUpdateRequest(BaseModel):
    title: Optional[str] = None
    pinned: Optional[bool] = None
    focus: Optional[str] = None
    project_id: Optional[int] = None


class MessageSaveRequest(BaseModel):
    role: str
    content: str
    has_image: bool = False


class ProjectCreateRequest(BaseModel):
    name: str
    instructions: str = ""


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = None
    instructions: Optional[str] = None


class ShareCreateRequest(BaseModel):
    chat_id: Optional[str] = None
    title: str = "Shared chat"
    messages: list[dict]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.get("/api/config")
async def get_config() -> dict:
    providers_info = {}
    for key, prov in PROVIDERS.items():
        providers_info[key] = {
            "label": PROVIDER_LABELS[key],
            "models": PROVIDER_MODELS[key],
            "available": prov.is_available(),
            "capabilities": prov.capabilities,
        }
    return {
        "app_name": APP_NAME,
        "default_provider": DEFAULT_PROVIDER,
        "default_model": DEFAULT_MODEL,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "max_file_bytes": MAX_FILE_BYTES,
        "max_attachments": MAX_ATTACHMENTS,
        "focus_options": FOCUS_OPTIONS,
        "suggestion_cards": SUGGESTION_CARDS,
        "providers": providers_info,
    }


@app.post("/api/chat")
async def chat_endpoint(
    request: Request,
    prompt: str = Form(""),
    focus: str = Form("Auto"),
    provider: str = Form(DEFAULT_PROVIDER),
    model: str = Form(DEFAULT_MODEL),
    temperature: float = Form(0.7),
    history_json: str = Form("[]"),
    project_id: Optional[int] = Form(None),
    images: list[UploadFile] = File(default=[]),
    files: list[UploadFile] = File(default=[]),
    audio: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    try:
        prov = get_provider(provider)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})

    if not prov.is_available():
        return JSONResponse(
            status_code=400,
            content={"message": f"{PROVIDER_LABELS.get(provider, provider)} API key is not configured."},
        )

    total_attachments = len(images) + len(files) + (1 if audio is not None else 0)
    if total_attachments > MAX_ATTACHMENTS:
        return JSONResponse(
            status_code=400,
            content={"message": f"Maximum {MAX_ATTACHMENTS} attachments allowed per message."},
        )

    if images and not prov.capabilities.get("vision"):
        return JSONResponse(
            status_code=400,
            content={"message": "Selected model does not support image attachments."},
        )

    processed_images: list[bytes] = []
    for img in images:
        raw_img = await img.read()
        if not raw_img:
            continue
        if len(raw_img) > MAX_FILE_BYTES:
            return JSONResponse(status_code=400, content={"message": "Image exceeds the 10 MB limit."})
        try:
            processed_images.append(process_image(raw_img))
        except Exception:
            return JSONResponse(status_code=400, content={"message": "Unsupported or corrupted image file."})

    extracted_docs: list[str] = []
    for doc in files:
        raw_doc = await doc.read()
        if not raw_doc:
            continue
        try:
            txt = extract_text_from_file(doc.filename or "file.txt", raw_doc)
            if txt:
                extracted_docs.append(f"[File: {doc.filename}]\n{txt}")
        except ValueError as exc:
            return JSONResponse(status_code=400, content={"message": str(exc)})

    audio_bytes: Optional[bytes] = None
    if audio is not None:
        raw_aud = await audio.read()
        if raw_aud:
            if len(raw_aud) > MAX_FILE_BYTES:
                return JSONResponse(status_code=400, content={"message": "Audio exceeds the 10 MB limit."})
            audio_bytes = raw_aud

    user_prompt = prompt.strip()
    if extracted_docs:
        docs_block = "\n\n".join(extracted_docs)
        user_prompt = f"{docs_block}\n\n{user_prompt}".strip()

    audios_for_provider: list[bytes] = []
    if audio_bytes:
        if prov.capabilities.get("audio"):
            audios_for_provider.append(audio_bytes)
        else:
            gemini_prov = get_provider("gemini")
            if not gemini_prov.is_available():
                return JSONResponse(
                    status_code=400,
                    content={"message": "Selected model lacks audio support and Gemini key is missing for transcription."},
                )
            try:
                transcript = gemini_prov.transcribe_audio(audio_bytes)
                user_prompt = f"[Voice transcript]: {transcript}\n\n{user_prompt}".strip()
            except Exception:
                return JSONResponse(status_code=400, content={"message": "Could not transcribe voice recording."})

    if not user_prompt and not processed_images and not audios_for_provider:
        return JSONResponse(status_code=400, content={"message": "Enter a message or attach a file."})

    try:
        raw_history = json.loads(history_json) if history_json else []
    except Exception:
        raw_history = []

    history_payload = build_history(
        raw_history + [{"role": "user", "content": user_prompt, "has_image": bool(processed_images)}]
    )

    project_instructions = ""
    project_context = ""
    if project_id is not None:
        user = get_current_user(request, db)
        if user:
            proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
            if proj:
                project_instructions = proj.instructions or ""
                if proj.files:
                    project_context = "\n\n".join(
                        f"[{pf.filename}]\n{pf.extracted_text}" for pf in proj.files
                    )

    resolved_focus = route_focus(focus, user_prompt, has_image=bool(processed_images or history_payload["recent_image_b64"]))
    sys_instruction = get_system_instruction(resolved_focus, project_instructions, project_context)

    attachments = {
        "images": processed_images,
        "audios": audios_for_provider,
        "recent_image_b64": None if processed_images else history_payload["recent_image_b64"],
    }

    def event_generator():
        saw_done = False
        try:
            for item in prov.stream(
                messages=history_payload["messages"],
                attachments=attachments,
                model=model,
                temperature=temperature,
                system_instruction=sys_instruction,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            ):
                ev = item.get("event")
                if ev == "token":
                    yield _sse("token", {"text": item.get("text", "")})
                elif ev == "error":
                    yield _sse("error", {"message": item.get("message", "Generation failed.")})
                    return
                elif ev == "done":
                    saw_done = True
                    yield _sse("done", {})
                    return
            if not saw_done:
                yield _sse("error", {"message": "Stream ended unexpectedly."})
        except Exception:
            yield _sse("error", {"message": "Stream interrupted unexpectedly."})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/preview")
async def preview_endpoint(
    image: UploadFile = File(...),
    grayscale: bool = Form(False),
    edge_detection: bool = Form(False),
    brightness: float = Form(1.0),
    contrast: float = Form(1.0),
):
    raw_bytes = await image.read()
    if len(raw_bytes) > MAX_FILE_BYTES:
        return JSONResponse(status_code=400, content={"message": "Image exceeds the 10 MB limit."})
    try:
        processed_bytes = process_image(
            raw_bytes,
            grayscale=grayscale,
            edge_detection=edge_detection,
            brightness=brightness,
            contrast=contrast,
        )
        metadata = extract_image_metadata(raw_bytes)
        encoded = base64.b64encode(processed_bytes).decode("ascii")
        return {"preview_data_url": f"data:image/jpeg;base64,{encoded}", "metadata": metadata}
    except Exception:
        return JSONResponse(status_code=400, content={"message": "Invalid or unsupported image file."})


@app.post("/api/files/extract")
async def extract_file_endpoint(file: UploadFile = File(...)):
    raw_bytes = await file.read()
    try:
        text = extract_text_from_file(file.filename or "document.txt", raw_bytes)
        return {"filename": file.filename, "text": text}
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})


@app.post("/api/tts")
async def tts_endpoint(payload: TTSRequest):
    try:
        audio_bytes = text_to_speech_bytes(payload.text, lang=payload.lang)
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except ValueError:
        return JSONResponse(status_code=400, content={"message": "No speakable text found."})
    except Exception:
        return JSONResponse(status_code=500, content={"message": "Text-to-speech service failed."})


# ---------------- Auth Routes ----------------
@app.post("/api/auth/signup")
async def signup(payload: SignupRequest, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if not email or "@" not in email:
        return JSONResponse(status_code=400, content={"message": "Enter a valid email address."})
    if len(payload.password) < 6:
        return JSONResponse(status_code=400, content={"message": "Password must be at least 6 characters."})
    if db.query(User).filter(User.email == email).first():
        return JSONResponse(status_code=409, content={"message": "An account with this email already exists."})

    name = payload.name.strip() or email.split("@")[0]
    user = User(email=email, name=name, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    set_session_cookie(response, user.id)
    return {"id": user.id, "email": user.email, "name": user.name}


@app.post("/api/auth/login")
async def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        return JSONResponse(status_code=401, content={"message": "Invalid email or password."})
    set_session_cookie(response, user.id)
    return {"id": user.id, "email": user.email, "name": user.name}


@app.post("/api/auth/logout")
async def logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}


@app.get("/api/auth/me")
async def auth_me(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": {"id": user.id, "email": user.email, "name": user.name}}


# ---------------- Chats Persistence Routes ----------------
@app.get("/api/chats")
async def list_chats(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    chats = (
        db.query(Chat)
        .filter(Chat.user_id == user.id)
        .order_by(Chat.pinned.desc(), Chat.updated_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "pinned": c.pinned,
            "focus": c.focus,
            "project_id": c.project_id,
            "messages": [
                {"role": m.role, "content": m.content, "has_image": m.has_image}
                for m in c.messages
            ],
        }
        for c in chats
    ]


@app.post("/api/chats")
async def create_chat(payload: ChatCreateRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    chat_id = payload.id or f"chat_{secrets.token_hex(6)}"
    chat = Chat(
        id=chat_id,
        user_id=user.id,
        title=payload.title[:200],
        focus=payload.focus,
        project_id=payload.project_id,
    )
    db.add(chat)
    db.commit()
    return {"id": chat.id, "title": chat.title, "pinned": chat.pinned, "focus": chat.focus, "project_id": chat.project_id, "messages": []}


@app.patch("/api/chats/{chat_id}")
async def update_chat(chat_id: str, payload: ChatUpdateRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == user.id).first()
    if not chat:
        return JSONResponse(status_code=404, content={"message": "Chat not found."})
    if payload.title is not None:
        chat.title = payload.title[:200]
    if payload.pinned is not None:
        chat.pinned = payload.pinned
    if payload.focus is not None:
        chat.focus = payload.focus
    if payload.project_id is not None:
        chat.project_id = payload.project_id
    db.commit()
    return {"ok": True}


@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id: str, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == user.id).first()
    if not chat:
        return JSONResponse(status_code=404, content={"message": "Chat not found."})
    db.delete(chat)
    db.commit()
    return {"ok": True}


@app.post("/api/chats/{chat_id}/messages")
async def save_message(chat_id: str, payload: MessageSaveRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == user.id).first()
    if not chat:
        return JSONResponse(status_code=404, content={"message": "Chat not found."})
    msg = Message(chat_id=chat.id, role=payload.role, content=payload.content, has_image=payload.has_image)
    db.add(msg)
    db.commit()
    return {"id": msg.id}


# ---------------- Projects Routes ----------------
@app.get("/api/projects")
async def list_projects(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return []
    projects = db.query(Project).filter(Project.user_id == user.id).order_by(Project.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "instructions": p.instructions,
            "files": [{"id": f.id, "filename": f.filename} for f in p.files],
        }
        for p in projects
    ]


@app.post("/api/projects")
async def create_project(payload: ProjectCreateRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in to create projects."})
    name = payload.name.strip()
    if not name:
        return JSONResponse(status_code=400, content={"message": "Project name is required."})
    proj = Project(user_id=user.id, name=name[:120], instructions=payload.instructions)
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return {"id": proj.id, "name": proj.name, "instructions": proj.instructions, "files": []}


@app.patch("/api/projects/{project_id}")
async def update_project(project_id: int, payload: ProjectUpdateRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        return JSONResponse(status_code=404, content={"message": "Project not found."})
    if payload.name is not None:
        proj.name = payload.name.strip()[:120]
    if payload.instructions is not None:
        proj.instructions = payload.instructions
    db.commit()
    return {"ok": True}


@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        return JSONResponse(status_code=404, content={"message": "Project not found."})
    db.delete(proj)
    db.commit()
    return {"ok": True}


@app.post("/api/projects/{project_id}/files")
async def upload_project_file(project_id: int, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Sign in required."})
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        return JSONResponse(status_code=404, content={"message": "Project not found."})
    raw = await file.read()
    try:
        text = extract_text_from_file(file.filename or "file.txt", raw)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})
    pf = ProjectFile(project_id=proj.id, filename=file.filename or "file.txt", extracted_text=text)
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return {"id": pf.id, "filename": pf.filename}


# ---------------- Share Routes ----------------
@app.post("/api/share")
async def create_share(payload: ShareCreateRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    share_id = secrets.token_urlsafe(7)[:10]
    clean_msgs = [
        {"role": m.get("role", "user"), "content": m.get("content", "")}
        for m in payload.messages
        if not m.get("incomplete")
    ]
    share = Share(
        id=share_id,
        chat_id=payload.chat_id,
        user_id=user.id if user else None,
        title=payload.title[:200],
        messages_json=json.dumps(clean_msgs),
    )
    db.add(share)
    db.commit()
    return {"id": share_id, "url": f"/s/{share_id}"}


@app.delete("/api/share/{share_id}")
async def revoke_share(share_id: str, request: Request, db: Session = Depends(get_db)):
    share = db.query(Share).filter(Share.id == share_id).first()
    if not share:
        return JSONResponse(status_code=404, content={"message": "Share link not found."})
    user = get_current_user(request, db)
    if share.user_id is not None and (not user or user.id != share.user_id):
        return JSONResponse(status_code=403, content={"message": "Not authorized to revoke this link."})
    share.revoked = True
    db.commit()
    return {"ok": True}


@app.get("/s/{share_id}", response_class=HTMLResponse)
async def view_share(share_id: str, db: Session = Depends(get_db)):
    share = db.query(Share).filter(Share.id == share_id, Share.revoked.is_(False)).first()
    if not share:
        return HTMLResponse(
            content=f"<!DOCTYPE html><html lang='en' data-theme='dark'><head><meta charset='utf-8'><title>{html.escape(APP_NAME)}</title><link rel='stylesheet' href='/static/styles.css'></head><body class='share-body'><main class='share-main'><h1>Share link unavailable</h1><p>This shared conversation was revoked or does not exist.</p></main></body></html>",
            status_code=404,
        )
    messages = json.loads(share.messages_json or "[]")
    items_html = []
    for m in messages:
        role = m.get("role", "user")
        content = html.escape(m.get("content", "")).replace("\n", "<br>")
        if role == "user":
            items_html.append(f"<div class='msg-row user'><div class='user-chip'>{content}</div></div>")
        else:
            items_html.append(f"<div class='msg-row assistant'><div class='assistant-prose'>{content}</div></div>")

    page = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(share.title)} - {html.escape(APP_NAME)}</title>
  <link rel="stylesheet" href="/static/styles.css" />
</head>
<body class="share-body">
  <header class="topbar">
    <div class="topbar-left"><span class="brand-name">{html.escape(APP_NAME)}</span></div>
    <div class="topbar-right"><span class="muted-label">Read-only snapshot</span></div>
  </header>
  <main class="share-scroll">
    <div class="chat-canvas">
      <h1 class="share-title">{html.escape(share.title)}</h1>
      <div class="messages-list">{"".join(items_html)}</div>
    </div>
  </main>
</body>
</html>"""
    return HTMLResponse(content=page)


STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(status_code=404, content={"message": "Frontend not found."})
    return FileResponse(str(index_file))
