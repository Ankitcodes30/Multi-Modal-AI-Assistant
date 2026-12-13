"""FastAPI server for Percepta."""

import base64
import html
import json
import os
import re
import secrets
import shutil
from pathlib import Path
from typing import Optional
from urllib.parse import quote
import uuid
import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    ISSUE_REPORT_EMAIL,
    MAX_ATTACHMENTS,
    MAX_FILE_BYTES,
    MAX_OUTPUT_TOKENS,
    PROVIDER_LABELS,
    PROVIDER_MODELS,
    SESSION_SECRET,
    UPLOADS_DIR,
)
from core.auth import (
    EMAIL_RE,
    check_rate_limit,
    create_server_session,
    get_current_user,
    get_owned_or_404,
    hash_password,
    oauth,
    process_google_userinfo,
    require_user,
    revoke_all_sessions,
    revoke_current_session,
    verify_csrf,
    verify_password,
)
from core.db import delete_fts_chat, get_db, init_db, sync_fts_chat_title, sync_fts_message
from core.files import extract_text_from_file
from core.youtube import extract_video_id, fetch_transcript, find_question_timestamps
from core.history import build_history
from core.models import Chat, Message, Project, ProjectFile, ProjectMember, Share, UploadedFile, User, UserSettings
from core.personas import FOCUS_OPTIONS, SUGGESTION_CARDS, get_system_instruction
from core.providers import PROVIDERS, get_provider
from core.providers.base import friendly_error_message
from core.router import route_focus
from core.vision import extract_image_metadata, process_image
from core.voice import detect_tts_lang, text_to_speech_bytes

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

init_db()
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=APP_NAME)
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, same_site="lax")


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"message": str(exc.detail)})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"message": "An unexpected error occurred."})


class TTSRequest(BaseModel):
    text: str
    lang: str = "auto"
    reply_lang: str = "auto"
    tld: str = "com"


class ProjectMemberRequest(BaseModel):
    email: str
    role: str = "read"


class ProjectMemberUpdateRequest(BaseModel):
    role: str


class ImageGenRequest(BaseModel):
    prompt: str
    provider: str = DEFAULT_PROVIDER
    history: list[dict] = []
    source_image_data_url: Optional[str] = None


class YouTubeNavigateRequest(BaseModel):
    url: str
    query: str


class SignupRequest(BaseModel):
    email: str
    name: str = ""
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class DeleteAccountRequest(BaseModel):
    email: str


class GuestImportRequest(BaseModel):
    chats: list[dict]


class SettingsUpdateRequest(BaseModel):
    theme: Optional[str] = None
    ui_lang: Optional[str] = None
    reply_lang: Optional[str] = None
    default_provider: Optional[str] = None
    default_model: Optional[str] = None
    default_focus: Optional[str] = None
    tts_enabled: Optional[bool] = None
    tts_lang: Optional[str] = None
    tts_voice: Optional[str] = None
    tts_speed: Optional[float] = None
    tts_autoplay: Optional[bool] = None
    temperature: Optional[float] = None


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
    image_url: str = ""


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


def _sanitize_filename(name: str) -> str:
    base = Path(name or "file").name
    clean = "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in base)
    return clean[:120] or "file"


def _get_or_create_settings(db: Session, user: User) -> UserSettings:
    st_row = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    if not st_row:
        st_row = UserSettings(user_id=user.id)
        db.add(st_row)
        db.commit()
        db.refresh(st_row)
    return st_row


def _serialize_settings(s: UserSettings) -> dict:
    return {
        "theme": s.theme,
        "ui_lang": s.ui_lang,
        "reply_lang": s.reply_lang,
        "default_provider": s.default_provider,
        "default_model": s.default_model,
        "default_focus": s.default_focus,
        "tts_enabled": s.tts_enabled,
        "tts_lang": s.tts_lang,
        "tts_voice": getattr(s, "tts_voice", "com") or "com",
        "tts_speed": getattr(s, "tts_speed", 1.25) or 1.25,
        "tts_autoplay": s.tts_autoplay,
        "temperature": s.temperature,
        "tokens_used": getattr(s, "tokens_used", 0) or 0,
        "token_limit": getattr(s, "token_limit", 100000) or 100000,
    }


def _get_project_access(db: Session, project_id: int, user: User) -> tuple[Project, str]:
    """Return (Project, role) where role is 'owner' | 'write' | 'read', or raise 404."""
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Not found.")
    if proj.user_id == user.id:
        return proj, "owner"
    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user.id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Not found.")
    return proj, member.role


def _get_chat_access(db: Session, chat_id: str, user: User) -> tuple[Chat, str]:
    """Return (Chat, role) for owned chat or shared project chat, else 404."""
    chat = db.query(Chat).filter(Chat.id == chat_id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Not found.")
    if chat.user_id == user.id:
        return chat, "owner"
    if chat.project_id is not None:
        _proj, role = _get_project_access(db, chat.project_id, user)
        return chat, role
    raise HTTPException(status_code=404, detail="Not found.")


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
        "app_version": APP_VERSION,
        "issue_report_email": ISSUE_REPORT_EMAIL,
        "google_auth_enabled": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET),
        "default_provider": DEFAULT_PROVIDER,
        "default_model": DEFAULT_MODEL,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "max_file_bytes": MAX_FILE_BYTES,
        "max_attachments": MAX_ATTACHMENTS,
        "focus_options": FOCUS_OPTIONS,
        "suggestion_cards": SUGGESTION_CARDS,
        "providers": providers_info,
    }


# ---------------- Authentication Routes ----------------
@app.post("/api/auth/signup", dependencies=[Depends(verify_csrf)])
async def signup(payload: SignupRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    check_rate_limit(ip, email)

    if not EMAIL_RE.match(email):
        return JSONResponse(status_code=400, content={"message": "Enter a valid email address."})
    if len(payload.password) < 8:
        return JSONResponse(status_code=400, content={"message": "Password must be at least 8 characters."})
    if db.query(User).filter(User.email == email).first():
        return JSONResponse(status_code=400, content={"message": "Unable to create account with this email."})

    name = payload.name.strip() or email.split("@")[0]
    user = User(email=email, name=name, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    db.add(UserSettings(user_id=user.id))
    db.commit()

    create_server_session(request, response, db, user.id)
    return {"id": user.id, "email": user.email, "name": user.name, "picture": user.picture}


@app.post("/api/auth/login", dependencies=[Depends(verify_csrf)])
async def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    check_rate_limit(ip, email)

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash or ""):
        return JSONResponse(status_code=401, content={"message": "Incorrect email or password."})

    create_server_session(request, response, db, user.id)
    return {"id": user.id, "email": user.email, "name": user.name, "picture": user.picture}


@app.post("/api/auth/logout", dependencies=[Depends(verify_csrf)])
async def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    revoke_current_session(request, response, db)
    return {"ok": True}


@app.post("/api/auth/logout-all", dependencies=[Depends(verify_csrf)])
async def logout_all(response: Response, user: User = Depends(require_user), db: Session = Depends(get_db)):
    revoke_all_sessions(response, db, user.id)
    return {"ok": True}


@app.get("/api/auth/me")
async def auth_me(user: User | None = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user:
        return {"authenticated": False, "user": None, "settings": None}
    st_row = _get_or_create_settings(db, user)
    return {
        "authenticated": True,
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "picture": user.picture or "",
        },
        "settings": _serialize_settings(st_row),
    }


@app.get("/auth/google/login")
async def google_login(request: Request):
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET) or not hasattr(oauth, "google"):
        return JSONResponse(status_code=503, content={"message": "Google sign-in is not configured."})
    redirect_uri = str(request.url_for("google_callback"))
    return await oauth.google.authorize_redirect(request, redirect_uri)


@app.get("/auth/google/callback", name="google_callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    if not hasattr(oauth, "google"):
        return RedirectResponse(url="/?auth_error=google_not_configured")
    try:
        token = await oauth.google.authorize_access_token(request)
        userinfo = token.get("userinfo")
        if not userinfo:
            userinfo = await oauth.google.userinfo(token=token)
        user = process_google_userinfo(db, dict(userinfo))
        resp = RedirectResponse(url="/")
        create_server_session(request, resp, db, user.id)
        return resp
    except HTTPException as exc:
        return RedirectResponse(url=f"/?auth_error={exc.detail}")
    except Exception:
        return RedirectResponse(url="/?auth_error=Google+sign-in+failed")


# ---------------- Settings & Account Data Routes ----------------
@app.get("/api/settings")
async def get_settings(user: User = Depends(require_user), db: Session = Depends(get_db)):
    return _serialize_settings(_get_or_create_settings(db, user))


@app.patch("/api/settings", dependencies=[Depends(verify_csrf)])
async def update_settings(
    payload: SettingsUpdateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    st_row = _get_or_create_settings(db, user)
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(st_row, field, val)
    db.commit()
    db.refresh(st_row)
    return _serialize_settings(st_row)


@app.post("/api/account/import-guest", dependencies=[Depends(verify_csrf)])
async def import_guest_chats(
    payload: GuestImportRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    imported = 0
    for c in payload.chats:
        msgs = c.get("messages") or []
        if not msgs:
            continue
        chat_id = f"chat_{secrets.token_hex(6)}"
        title = str(c.get("title") or "New chat")[:200]
        chat = Chat(
            id=chat_id,
            user_id=user.id,
            title=title,
            pinned=bool(c.get("pinned", False)),
            focus=str(c.get("focus") or "Auto")[:40],
        )
        db.add(chat)
        db.flush()
        for m in msgs:
            if m.get("incomplete"):
                continue
            role = "model" if m.get("role") in ("assistant", "model") else "user"
            content = str(m.get("content") or "")
            msg = Message(chat_id=chat.id, role=role, content=content, has_image=bool(m.get("has_image")))
            db.add(msg)
            db.flush()
            sync_fts_message(db, user.id, chat.id, msg.id, title, content)
        imported += 1
    db.commit()
    return {"imported": imported}


@app.get("/api/account/export")
async def export_user_data(user: User = Depends(require_user), db: Session = Depends(get_db)):
    chats = db.query(Chat).filter(Chat.user_id == user.id).all()
    projects = db.query(Project).filter(Project.user_id == user.id).all()
    st_row = _get_or_create_settings(db, user)
    data = {
        "user": {"email": user.email, "name": user.name},
        "settings": _serialize_settings(st_row),
        "projects": [
            {
                "id": p.id,
                "name": p.name,
                "instructions": p.instructions,
                "files": [{"filename": f.filename, "extracted_text": f.extracted_text} for f in p.files],
            }
            for p in projects
        ],
        "chats": [
            {
                "id": c.id,
                "title": c.title,
                "pinned": c.pinned,
                "focus": c.focus,
                "messages": [{"role": m.role, "content": m.content} for m in c.messages],
            }
            for c in chats
        ],
    }
    return Response(
        content=json.dumps(data, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="percepta-data-export.json"'},
    )


@app.delete("/api/account", dependencies=[Depends(verify_csrf)])
async def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if payload.email.strip().lower() != user.email.lower():
        return JSONResponse(status_code=400, content={"message": "Email does not match your account."})

    # Delete FTS5 entries for this user
    db.execute(text("DELETE FROM search_fts WHERE user_id = :uid"), {"uid": user.id})

    # Delete user's uploaded files directory on disk
    user_dir = UPLOADS_DIR / str(user.id)
    if user_dir.exists():
        shutil.rmtree(user_dir, ignore_errors=True)

    # Cascade delete user (sessions, settings, chats->messages, projects->project_files, shares, uploaded_files)
    db.delete(user)
    db.commit()
    response.delete_cookie(key="percepta_session", samesite="lax")
    return {"ok": True}


# ---------------- Protected Uploaded Files ----------------
@app.post("/api/files/upload", dependencies=[Depends(verify_csrf)])
async def upload_user_file(
    file: UploadFile = File(...),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if not raw:
        return JSONResponse(status_code=400, content={"message": "File is empty."})
    if len(raw) > MAX_FILE_BYTES:
        return JSONResponse(status_code=400, content={"message": "File exceeds the 10 MB limit."})

    safe_name = _sanitize_filename(file.filename or "file")
    file_id = uuid.uuid4().hex
    user_dir = UPLOADS_DIR / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    rel_path = f"{user.id}/{file_id}"
    (UPLOADS_DIR / rel_path).write_bytes(raw)

    rec = UploadedFile(
        id=file_id,
        user_id=user.id,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        storage_relpath=rel_path,
        size_bytes=len(raw),
    )
    db.add(rec)
    db.commit()
    return {"id": rec.id, "filename": rec.filename, "size_bytes": rec.size_bytes}


@app.get("/api/files/{file_id}")
async def download_user_file(
    file_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    rec = get_owned_or_404(db, UploadedFile, file_id, user)
    target = UPLOADS_DIR / rec.storage_relpath
    if not target.exists():
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(str(target), media_type=rec.content_type, filename=rec.filename)


@app.post("/api/files/extract", dependencies=[Depends(verify_csrf)])
async def extract_file_endpoint(file: UploadFile = File(...)):
    raw_bytes = await file.read()
    try:
        text_out = extract_text_from_file(file.filename or "document.txt", raw_bytes)
        return {"filename": _sanitize_filename(file.filename or "document.txt"), "text": text_out}
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})


# ---------------- Chat, Preview, TTS ----------------
@app.post("/api/chat", dependencies=[Depends(verify_csrf)])
async def chat_endpoint(
    request: Request,
    prompt: str = Form(""),
    focus: str = Form("Auto"),
    provider: str = Form(DEFAULT_PROVIDER),
    model: str = Form(DEFAULT_MODEL),
    temperature: float = Form(0.7),
    reply_lang: str = Form("auto"),
    history_json: str = Form("[]"),
    project_id: Optional[int] = Form(None),
    images: list[UploadFile] = File(default=[]),
    files: list[UploadFile] = File(default=[]),
    audio: Optional[UploadFile] = File(None),
    user: User | None = Depends(get_current_user),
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
        return JSONResponse(status_code=400, content={"message": "Selected model does not support image attachments."})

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
                extracted_docs.append(f"[File: {_sanitize_filename(doc.filename or 'file')}]\n{txt}")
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
        user_prompt = f"{'\n\n'.join(extracted_docs)}\n\n{user_prompt}".strip()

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
    if project_id is not None and user:
        proj, proj_role = _get_project_access(db, project_id, user)
        if proj_role == "read":
            return JSONResponse(status_code=403, content={"message": "You have read-only access to this project."})
        project_instructions = proj.instructions or ""
        if proj.files:
            project_context = "\n\n".join(f"[{pf.filename}]\n{pf.extracted_text}" for pf in proj.files)

    resolved_focus = route_focus(
        focus, user_prompt, has_image=bool(processed_images or history_payload["recent_image_b64"])
    )
    sys_instruction = get_system_instruction(
        resolved_focus, project_instructions, project_context, reply_lang=reply_lang
    )

    attachments = {
        "images": processed_images,
        "audios": audios_for_provider,
        "recent_image_b64": None if processed_images else history_payload["recent_image_b64"],
    }

    def event_generator():
        saw_done = False
        reply_chars = 0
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
                    chunk_text = item.get("text", "")
                    reply_chars += len(chunk_text)
                    yield _sse("token", {"text": chunk_text})
                elif ev == "error":
                    yield _sse("error", {"message": item.get("message", "Generation failed.")})
                    return
                elif ev == "done":
                    saw_done = True
                    delta_tokens = max(1, (len(user_prompt) + reply_chars) // 4)
                    done_payload = {"delta_tokens": delta_tokens}
                    if user:
                        st_row = _get_or_create_settings(db, user)
                        st_row.tokens_used = (st_row.tokens_used or 0) + delta_tokens
                        db.commit()
                        done_payload["tokens_used"] = st_row.tokens_used
                        done_payload["token_limit"] = st_row.token_limit or 100000
                    yield _sse("done", done_payload)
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


@app.post("/api/preview", dependencies=[Depends(verify_csrf)])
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


@app.post("/api/tts", dependencies=[Depends(verify_csrf)])
async def tts_endpoint(payload: TTSRequest):
    try:
        effective_lang = detect_tts_lang(payload.text, payload.reply_lang if payload.lang == "auto" else payload.lang)
        audio_bytes = text_to_speech_bytes(payload.text, lang=effective_lang, tld=payload.tld)
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except ValueError:
        return JSONResponse(status_code=400, content={"message": "No speakable text found."})
    except Exception:
        return JSONResponse(status_code=500, content={"message": "Text-to-speech service failed."})


@app.post("/api/audio/transcribe", dependencies=[Depends(verify_csrf)])
async def transcribe_audio_endpoint(audio: UploadFile = File(...)):
    raw = await audio.read()
    if not raw:
        return JSONResponse(status_code=400, content={"message": "Audio recording is empty."})
    if len(raw) > MAX_FILE_BYTES:
        return JSONResponse(status_code=400, content={"message": "Audio exceeds the 10 MB limit."})
    gemini_prov = get_provider("gemini")
    if not gemini_prov.is_available():
        return JSONResponse(status_code=400, content={"message": "Gemini API key is required for transcription."})
    try:
        transcript = gemini_prov.transcribe_audio(raw)
        return {"text": transcript}
    except Exception:
        return JSONResponse(status_code=500, content={"message": "Could not transcribe audio."})


@app.post("/api/youtube/navigate", dependencies=[Depends(verify_csrf)])
async def youtube_navigate_endpoint(payload: YouTubeNavigateRequest):
    try:
        video_id = extract_video_id(payload.url)
        segments = fetch_transcript(video_id)
        gemini_prov = get_provider("gemini")
        result = find_question_timestamps(segments, payload.query, gemini_provider=gemini_prov, video_id=video_id)
        return {
            "video_id": video_id,
            "query": payload.query.strip(),
            **result,
        }
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})
    except Exception:
        return JSONResponse(status_code=500, content={"message": "Failed to analyze YouTube video."})


def _refine_image_prompt(
    prompt: str,
    history: list[dict],
    source_image_data_url: Optional[str] = None,
) -> str:
    """Use Gemini text/vision to turn user prompt + context/image edits into an accurate visual prompt."""
    gemini_prov = get_provider("gemini")
    if not gemini_prov.is_available():
        return prompt
    try:
        from google.genai import types

        client = gemini_prov._get_client()
        parts: list = []
        if source_image_data_url and "," in source_image_data_url:
            header, b64 = source_image_data_url.split(",", 1)
            mime = header.split(";")[0].split(":")[1] if ":" in header else "image/jpeg"
            parts.append(types.Part.from_bytes(data=base64.b64decode(b64), mime_type=mime))
            instruction = (
                "Look at the attached image and apply the user's edit request. "
                "Write a single concise, vivid image-generation prompt describing the complete edited scene "
                "(subject, exact position, facing direction, background, lighting). Output ONLY the prompt."
            )
        else:
            recent = "\n".join(
                f"{m.get('role', 'user')}: {m.get('content', '')[:300]}"
                for m in history[-4:]
                if m.get("content")
            )
            instruction = (
                "Convert the user's request (and recent context if they say 'it'/'this') into a single "
                "clear, accurate, detailed image-generation prompt. Pay strict attention to spatial positions "
                "(e.g. beside a riverbank vs inside water, facing toward something). Output ONLY the prompt."
            )
            if recent:
                parts.append(types.Part.from_text(text=f"Recent context:\n{recent}"))

        parts.append(types.Part.from_text(text=f"User request: {prompt}\n\n{instruction}"))
        for mname in gemini_prov.ordered_models(None):
            try:
                res = client.models.generate_content(model=mname, contents=parts)
                refined = (res.text or "").strip().strip('"')
                if refined:
                    return refined
            except Exception:
                continue
    except Exception:
        pass
    return prompt


DIAGRAM_INTENT_RE = re.compile(
    r"\b(flowchart|flow\s*chart|diagram|timeline|mind\s*map|architecture|workflow|roadmap|sequence|hierarchy|infographic|cheatsheet|cheat\s*sheet|visual\s*summary|comparison|notes)\b",
    re.IGNORECASE,
)


def _render_local_diagram_png(title: str, steps: list[str]) -> bytes:
    """Render a crisp, high-contrast flowchart PNG locally with Pillow (zero external dependency)."""
    import io
    from PIL import Image, ImageDraw, ImageFont

    width = 900
    pad = 40
    box_h = 64
    gap = 28
    height = max(360, 120 + len(steps) * (box_h + gap))
    img = Image.new("RGB", (width, height), "#0E0F11")
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arial.ttf", 24)
        font_body = ImageFont.truetype("arial.ttf", 17)
    except Exception:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()

    draw.text((pad, 28), title[:60], fill="#ECECEC", font=font_title)
    y = 84
    for idx, step in enumerate(steps[:10]):
        draw.rounded_rectangle(
            [pad, y, width - pad, y + box_h],
            radius=10,
            fill="#16181B",
            outline="#5B7CFA" if idx == 0 else "#2A2D32",
            width=2,
        )
        label = f"{idx + 1}. {step[:78]}"
        draw.text((pad + 18, y + 20), label, fill="#ECECEC", font=font_body)
        if idx < len(steps[:10]) - 1:
            cx = width // 2
            draw.line([(cx, y + box_h), (cx, y + box_h + gap)], fill="#5B7CFA", width=2)
            draw.polygon([(cx - 6, y + box_h + gap - 8), (cx + 6, y + box_h + gap - 8), (cx, y + box_h + gap)], fill="#5B7CFA")
        y += box_h + gap

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _generate_diagram_image(prompt: str, history: list[dict]) -> Optional[bytes]:
    """Generate a crisp PNG diagram/flowchart via Gemini Mermaid + mermaid.ink, with local Pillow fallback."""
    gemini_prov = get_provider("gemini")
    if not gemini_prov.is_available():
        return None
    try:
        from google.genai import types

        client = gemini_prov._get_client()
        recent = "\n".join(
            f"{m.get('role', 'user')}: {m.get('content', '')[:800]}"
            for m in history[-6:]
            if m.get("content")
        )
        sys_prompt = (
            "Generate a clean, easy-to-read Mermaid flowchart (flowchart TD or flowchart LR) "
            "summarizing the topic and recent conversation so the user can grasp it at a glance. "
            "Use short node labels in quotes like A[\"1950s: Rule-Based AI\"]. "
            "Avoid HTML tags or special characters inside labels. "
            "Output ONLY raw Mermaid code with NO markdown fences or explanation."
        )
        text_in = f"Recent conversation:\n{recent}\n\nUser request: {prompt}" if recent else prompt
        mermaid_code = ""
        for mname in gemini_prov.ordered_models(None):
            try:
                res = client.models.generate_content(
                    model=mname,
                    contents=[types.Part.from_text(text=text_in)],
                    config=types.GenerateContentConfig(system_instruction=sys_prompt),
                )
                raw = (res.text or "").strip()
                raw = re.sub(r"^```(?:mermaid)?\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw).strip()
                if raw:
                    mermaid_code = raw
                    break
            except Exception:
                continue

        if mermaid_code:
            b64 = base64.urlsafe_b64encode(mermaid_code.encode("utf-8")).decode("ascii")
            try:
                r = httpx.get(
                    f"https://mermaid.ink/img/{b64}?type=png&bgColor=0E0F11&theme=dark",
                    follow_redirects=True,
                    timeout=20.0,
                )
                if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/") and r.content:
                    return r.content
            except Exception:
                pass

            # Local Pillow fallback: extract node labels from Mermaid or lines
            labels = re.findall(r'\["([^"]+)"\]', mermaid_code)
            if not labels:
                labels = [ln.strip("-* ") for ln in mermaid_code.splitlines() if ln.strip()][:8]
            if labels:
                return _render_local_diagram_png(prompt[:55], labels)
    except Exception:
        return None
    return None


@app.post("/api/image/generate", dependencies=[Depends(verify_csrf)])
async def generate_image_endpoint(payload: ImageGenRequest):
    prompt = payload.prompt.strip()
    if not prompt:
        return JSONResponse(status_code=400, content={"message": "Enter a prompt to generate an image."})

    # 0. Crisp diagram/flowchart rendering when requested
    if DIAGRAM_INTENT_RE.search(prompt) and not payload.source_image_data_url:
        diagram_bytes = _generate_diagram_image(prompt, payload.history)
        if diagram_bytes:
            b64 = base64.b64encode(diagram_bytes).decode("ascii")
            return {"image_data_url": f"data:image/png;base64,{b64}", "caption": ""}

    refined_prompt = _refine_image_prompt(prompt, payload.history, payload.source_image_data_url)

    # 1. Try Gemini image generation if key has quota
    gemini_prov = get_provider("gemini")
    if gemini_prov.is_available():
        try:
            img_bytes, mime, caption = gemini_prov.generate_image(refined_prompt)
            b64 = base64.b64encode(img_bytes).decode("ascii")
            return {"image_data_url": f"data:{mime};base64,{b64}", "caption": caption}
        except Exception:
            pass

    # 2. Try Hugging Face Inference if HF_TOKEN has credits
    hf_token = os.getenv("HF_TOKEN", "").strip()
    if hf_token:
        try:
            import io
            from huggingface_hub import InferenceClient

            hf_client = InferenceClient(token=hf_token)
            pil_img = hf_client.text_to_image(refined_prompt, model="black-forest-labs/FLUX.1-schnell")
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return {"image_data_url": f"data:image/png;base64,{b64}", "caption": ""}
        except Exception:
            pass

    # 3. Free fallback via Pollinations (try flux, then default 512x512 with retry on 503)
    short_prompt = refined_prompt[:220]
    candidate_urls = [
        f"https://image.pollinations.ai/prompt/{quote(short_prompt)}?width=768&height=512&model=flux&nologo=true",
        f"https://image.pollinations.ai/prompt/{quote(short_prompt)}?width=512&height=512&nologo=true",
        f"https://image.pollinations.ai/prompt/{quote(short_prompt)}?width=512&height=512&nologo=true",
    ]
    for url in candidate_urls:
        try:
            r = httpx.get(url, follow_redirects=True, timeout=45.0)
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and ctype.startswith("image/") and r.content:
                b64 = base64.b64encode(r.content).decode("ascii")
                return {"image_data_url": f"data:{ctype.split(';')[0]};base64,{b64}", "caption": ""}
        except Exception:
            continue

    return JSONResponse(status_code=503, content={"message": "Image generation is temporarily unavailable. Please try again."})


# ---------------- FTS5 Search ----------------
@app.get("/api/search")
async def search_chats(q: str = "", user: User = Depends(require_user), db: Session = Depends(get_db)):
    query = q.strip()
    if not query:
        recent = (
            db.query(Chat)
            .filter(Chat.user_id == user.id)
            .order_by(Chat.updated_at.desc())
            .limit(5)
            .all()
        )
        return [
            {
                "chat_id": c.id,
                "message_id": None,
                "title": c.title,
                "snippet": "",
                "updated_at": c.updated_at.isoformat() if c.updated_at else "",
            }
            for c in recent
        ]

    if len(query) < 2:
        return []

    # Escape FTS5 special operators cleanly by quoting terms
    safe_terms = [f'"{tok.replace(chr(34), "")}"*' for tok in query.split() if tok]
    if not safe_terms:
        return []
    fts_expr = " ".join(safe_terms)

    rows = db.execute(
        text(
            """
            SELECT f.chat_id, f.message_id, f.title,
                   snippet(search_fts, 4, '<mark>', '</mark>', '...', 12) AS snip,
                   c.updated_at
            FROM search_fts f
            JOIN chats c ON c.id = f.chat_id
            WHERE f.user_id = :uid AND search_fts MATCH :expr
            ORDER BY c.updated_at DESC
            LIMIT 20
            """
        ),
        {"uid": user.id, "expr": fts_expr},
    ).fetchall()

    results = []
    for row in rows:
        results.append({
            "chat_id": row[0],
            "message_id": row[1] if row[1] else None,
            "title": row[2] or "New chat",
            "snippet": row[3] or "",
            "updated_at": str(row[4] or ""),
        })
    return results


# ---------------- Chats Persistence Routes ----------------
@app.get("/api/chats")
async def list_chats(
    project_id: Optional[int] = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if project_id is not None:
        _proj, _role = _get_project_access(db, project_id, user)
        chats = (
            db.query(Chat)
            .filter(Chat.project_id == project_id)
            .order_by(Chat.pinned.desc(), Chat.updated_at.desc())
            .all()
        )
    else:
        member_project_ids = [
            m.project_id
            for m in db.query(ProjectMember).filter(ProjectMember.user_id == user.id).all()
        ]
        if member_project_ids:
            chats = (
                db.query(Chat)
                .filter((Chat.user_id == user.id) | (Chat.project_id.in_(member_project_ids)))
                .order_by(Chat.pinned.desc(), Chat.updated_at.desc())
                .all()
            )
        else:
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
            "updated_at": c.updated_at.isoformat() if c.updated_at else "",
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "has_image": m.has_image,
                    "image_url": getattr(m, "image_url", "") or "",
                }
                for m in c.messages
            ],
        }
        for c in chats
    ]


@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    c, role = _get_chat_access(db, chat_id, user)
    return {
        "id": c.id,
        "title": c.title,
        "pinned": c.pinned,
        "focus": c.focus,
        "project_id": c.project_id,
        "access_role": role,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "has_image": m.has_image,
                "image_url": getattr(m, "image_url", "") or "",
            }
            for m in c.messages
        ],
    }


@app.post("/api/chats", dependencies=[Depends(verify_csrf)])
async def create_chat(payload: ChatCreateRequest, user: User = Depends(require_user), db: Session = Depends(get_db)):
    if payload.project_id is not None:
        _proj, role = _get_project_access(db, payload.project_id, user)
        if role == "read":
            return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
    chat_id = payload.id or f"chat_{secrets.token_hex(6)}"
    chat = Chat(
        id=chat_id,
        user_id=user.id,
        title=payload.title[:200],
        focus=payload.focus,
        project_id=payload.project_id,
    )
    db.add(chat)
    db.flush()
    sync_fts_message(db, user.id, chat.id, 0, chat.title, "")
    db.commit()
    return {
        "id": chat.id,
        "title": chat.title,
        "pinned": chat.pinned,
        "focus": chat.focus,
        "project_id": chat.project_id,
        "messages": [],
    }


@app.patch("/api/chats/{chat_id}", dependencies=[Depends(verify_csrf)])
async def update_chat(
    chat_id: str,
    payload: ChatUpdateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    chat, role = _get_chat_access(db, chat_id, user)
    if role == "read":
        return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
    if payload.title is not None:
        chat.title = payload.title[:200]
        sync_fts_chat_title(db, chat.id, chat.title)
    if payload.pinned is not None:
        chat.pinned = payload.pinned
    if payload.focus is not None:
        chat.focus = payload.focus
    if "project_id" in payload.model_fields_set:
        if payload.project_id is None or payload.project_id == 0:
            chat.project_id = None
        else:
            _p, prole = _get_project_access(db, payload.project_id, user)
            if prole == "read":
                return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
            chat.project_id = payload.project_id
    db.commit()
    return {"ok": True}


@app.delete("/api/chats/{chat_id}", dependencies=[Depends(verify_csrf)])
async def delete_chat(chat_id: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    chat = get_owned_or_404(db, Chat, chat_id, user)
    delete_fts_chat(db, chat.id)
    db.delete(chat)
    db.commit()
    return {"ok": True}


@app.post("/api/chats/{chat_id}/messages", dependencies=[Depends(verify_csrf)])
async def save_message(
    chat_id: str,
    payload: MessageSaveRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    chat, role = _get_chat_access(db, chat_id, user)
    if role == "read":
        return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
    msg = Message(
        chat_id=chat.id,
        role=payload.role,
        content=payload.content,
        has_image=payload.has_image,
        image_url=payload.image_url or "",
    )
    db.add(msg)
    db.flush()
    sync_fts_message(db, user.id, chat.id, msg.id, chat.title, msg.content)
    db.commit()
    return {"id": msg.id}


# ---------------- Projects Routes ----------------
def _serialize_project(p: Project, role: str) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "instructions": p.instructions,
        "my_role": role,
        "files": [{"id": f.id, "filename": f.filename} for f in p.files],
        "members": [
            {
                "id": m.id,
                "user_id": m.user_id,
                "email": m.user.email if m.user else "",
                "name": m.user.name if m.user else "",
                "role": m.role,
            }
            for m in p.members
        ],
    }


@app.get("/api/projects")
async def list_projects(user: User = Depends(require_user), db: Session = Depends(get_db)):
    owned = db.query(Project).filter(Project.user_id == user.id).order_by(Project.created_at.desc()).all()
    memberships = db.query(ProjectMember).filter(ProjectMember.user_id == user.id).all()
    out = [_serialize_project(p, "owner") for p in owned]
    seen_ids = {p.id for p in owned}
    for m in memberships:
        if m.project and m.project.id not in seen_ids:
            out.append(_serialize_project(m.project, m.role))
            seen_ids.add(m.project.id)
    return out


@app.get("/api/projects/{project_id}")
async def get_project(project_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    p, role = _get_project_access(db, project_id, user)
    return _serialize_project(p, role)


@app.post("/api/projects", dependencies=[Depends(verify_csrf)])
async def create_project(payload: ProjectCreateRequest, user: User = Depends(require_user), db: Session = Depends(get_db)):
    name = payload.name.strip()
    if not name:
        return JSONResponse(status_code=400, content={"message": "Project name is required."})
    proj = Project(user_id=user.id, name=name[:120], instructions=payload.instructions)
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return _serialize_project(proj, "owner")


@app.patch("/api/projects/{project_id}", dependencies=[Depends(verify_csrf)])
async def update_project(
    project_id: int,
    payload: ProjectUpdateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    proj, role = _get_project_access(db, project_id, user)
    if role == "read":
        return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
    if payload.name is not None:
        proj.name = payload.name.strip()[:120]
    if payload.instructions is not None:
        proj.instructions = payload.instructions
    db.commit()
    return {"ok": True}


@app.delete("/api/projects/{project_id}", dependencies=[Depends(verify_csrf)])
async def delete_project(project_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    proj = get_owned_or_404(db, Project, project_id, user)
    db.delete(proj)
    db.commit()
    return {"ok": True}


@app.post("/api/projects/{project_id}/files", dependencies=[Depends(verify_csrf)])
async def upload_project_file(
    project_id: int,
    file: UploadFile = File(...),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    proj, role = _get_project_access(db, project_id, user)
    if role == "read":
        return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
    raw = await file.read()
    safe_name = _sanitize_filename(file.filename or "file.txt")
    try:
        text_out = extract_text_from_file(safe_name, raw)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"message": str(exc)})
    pf = ProjectFile(user_id=user.id, project_id=proj.id, filename=safe_name, extracted_text=text_out)
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return {"id": pf.id, "filename": pf.filename}


@app.delete("/api/projects/{project_id}/files/{file_id}", dependencies=[Depends(verify_csrf)])
async def delete_project_file(
    project_id: int,
    file_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    proj, role = _get_project_access(db, project_id, user)
    if role == "read":
        return JSONResponse(status_code=403, content={"message": "Read-only access to this project."})
    pf = db.query(ProjectFile).filter(ProjectFile.id == file_id, ProjectFile.project_id == proj.id).first()
    if not pf:
        raise HTTPException(status_code=404, detail="Not found.")
    db.delete(pf)
    db.commit()
    return {"ok": True}


@app.post("/api/projects/{project_id}/members", dependencies=[Depends(verify_csrf)])
async def add_project_member(
    project_id: int,
    payload: ProjectMemberRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    proj = get_owned_or_404(db, Project, project_id, user)
    role = payload.role if payload.role in ("read", "write") else "read"
    target_email = payload.email.strip().lower()
    target_user = db.query(User).filter(User.email == target_email).first()
    if not target_user:
        return JSONResponse(status_code=404, content={"message": "No user found with that email."})
    if target_user.id == user.id:
        return JSONResponse(status_code=400, content={"message": "You are already the project owner."})

    existing = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == proj.id, ProjectMember.user_id == target_user.id)
        .first()
    )
    if existing:
        existing.role = role
        db.commit()
        return {"id": existing.id, "user_id": target_user.id, "email": target_user.email, "name": target_user.name, "role": existing.role}

    member = ProjectMember(project_id=proj.id, user_id=target_user.id, role=role)
    db.add(member)
    db.commit()
    db.refresh(member)
    return {"id": member.id, "user_id": target_user.id, "email": target_user.email, "name": target_user.name, "role": member.role}


@app.patch("/api/projects/{project_id}/members/{member_id}", dependencies=[Depends(verify_csrf)])
async def update_project_member(
    project_id: int,
    member_id: int,
    payload: ProjectMemberUpdateRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    proj = get_owned_or_404(db, Project, project_id, user)
    member = db.query(ProjectMember).filter(ProjectMember.id == member_id, ProjectMember.project_id == proj.id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Not found.")
    member.role = payload.role if payload.role in ("read", "write") else "read"
    db.commit()
    return {"ok": True, "role": member.role}


@app.delete("/api/projects/{project_id}/members/{member_id}", dependencies=[Depends(verify_csrf)])
async def remove_project_member(
    project_id: int,
    member_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    proj = get_owned_or_404(db, Project, project_id, user)
    member = db.query(ProjectMember).filter(ProjectMember.id == member_id, ProjectMember.project_id == proj.id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Not found.")
    db.delete(member)
    db.commit()
    return {"ok": True}


# ---------------- Share Routes ----------------
@app.post("/api/share", dependencies=[Depends(verify_csrf)])
async def create_share(
    payload: ShareCreateRequest,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share_id = secrets.token_urlsafe(9)  # >= 12 chars URL-safe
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


@app.delete("/api/share/{share_id}", dependencies=[Depends(verify_csrf)])
async def revoke_share(
    share_id: str,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    share = db.query(Share).filter(Share.id == share_id).first()
    if not share:
        raise HTTPException(status_code=404, detail="Not found.")
    if share.user_id is not None and (not user or user.id != share.user_id):
        raise HTTPException(status_code=404, detail="Not found.")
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
        raw_content = m.get("content", "")
        escaped = html.escape(raw_content)
        if role == "user":
            items_html.append(f"<div class='msg-row user'><div class='user-chip'>{escaped.replace(chr(10), '<br>')}</div></div>")
        else:
            items_html.append(f"<div class='msg-row assistant'><div class='assistant-prose' data-md='{escaped}'>{escaped.replace(chr(10), '<br>')}</div></div>")

    page = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(share.title)} - {html.escape(APP_NAME)}</title>
  <link rel="stylesheet" href="/static/vendor/github-dark.min.css" />
  <link rel="stylesheet" href="/static/styles.css" />
</head>
<body class="share-body">
  <header class="topbar">
    <div class="topbar-left"><img class="brand-logo" src="/static/logo.png" alt="{html.escape(APP_NAME)}" /></div>
    <div class="topbar-right"><span class="muted-label">Read-only snapshot</span></div>
  </header>
  <main class="share-scroll">
    <div class="chat-canvas">
      <h1 class="share-title">{html.escape(share.title)}</h1>
      <div class="messages-list">{"".join(items_html)}</div>
    </div>
  </main>
  <script src="/static/vendor/marked.min.js"></script>
  <script src="/static/vendor/purify.min.js"></script>
  <script src="/static/vendor/highlight.min.js"></script>
  <script>
    if (window.marked) {{
      window.marked.setOptions({{ breaks: true, gfm: true }});
      document.querySelectorAll(".assistant-prose[data-md]").forEach((el) => {{
        const dirty = window.marked.parse(el.getAttribute("data-md") || "");
        el.innerHTML = window.DOMPurify ? window.DOMPurify.sanitize(dirty) : dirty;
        el.querySelectorAll("pre code").forEach((code) => {{
          if (window.hljs) window.hljs.highlightElement(code);
        }});
      }});
    }}
  </script>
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
