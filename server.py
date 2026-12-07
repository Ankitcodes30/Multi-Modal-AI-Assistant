"""FastAPI server for the Multimodal AI Assistant."""

import base64
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.gemini import MODEL_CHAIN, is_api_key_loaded, stream_multimodal_response
from core.personas import PERSONAS
from core.vision import extract_image_metadata, process_image
from core.voice import text_to_speech_bytes

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Multimodal AI Assistant")


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"message": "An unexpected server error occurred. Please try again."},
    )


class TTSRequest(BaseModel):
    text: str
    lang: str = "en"


@app.get("/api/config")
async def get_config() -> dict:
    return {
        "api_key_loaded": is_api_key_loaded(),
        "models": MODEL_CHAIN,
        "default_model": MODEL_CHAIN[0],
        "personas": PERSONAS,
    }


@app.post("/api/chat")
async def chat_endpoint(
    prompt: str = Form(""),
    persona: str = Form("General"),
    model: str = Form(MODEL_CHAIN[0]),
    temperature: float = Form(0.7),
    image: Optional[UploadFile] = File(None),
    audio: Optional[UploadFile] = File(None),
):
    try:
        image_bytes: Optional[bytes] = None
        if image is not None:
            raw_img = await image.read()
            if raw_img:
                image_bytes = process_image(raw_img)

        audio_bytes: Optional[bytes] = None
        if audio is not None:
            raw_aud = await audio.read()
            if raw_aud:
                audio_bytes = raw_aud

        if not prompt.strip() and not image_bytes and not audio_bytes:
            return JSONResponse(
                status_code=400,
                content={"message": "Provide a message, image, or voice recording."},
            )

        return StreamingResponse(
            stream_multimodal_response(
                prompt=prompt,
                persona=persona,
                preferred_model=model,
                temperature=temperature,
                image_bytes=image_bytes,
                audio_bytes=audio_bytes,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"message": "Could not process the uploaded image or audio file."},
        )


@app.post("/api/preview")
async def preview_endpoint(
    image: UploadFile = File(...),
    grayscale: bool = Form(False),
    edge_detection: bool = Form(False),
    brightness: float = Form(1.0),
    contrast: float = Form(1.0),
):
    try:
        raw_bytes = await image.read()
        processed_bytes = process_image(
            raw_bytes,
            grayscale=grayscale,
            edge_detection=edge_detection,
            brightness=brightness,
            contrast=contrast,
        )
        metadata = extract_image_metadata(raw_bytes)
        encoded = base64.b64encode(processed_bytes).decode("ascii")
        return {
            "preview_data_url": f"data:image/jpeg;base64,{encoded}",
            "metadata": metadata,
        }
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"message": "Invalid or unsupported image file."},
        )


@app.post("/api/tts")
async def tts_endpoint(payload: TTSRequest):
    try:
        audio_bytes = text_to_speech_bytes(payload.text, lang=payload.lang)
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except ValueError:
        return JSONResponse(
            status_code=400,
            content={"message": "No speakable text found for voice synthesis."},
        )
    except Exception:
        return JSONResponse(
            status_code=500,
            content={"message": "Text-to-speech service is temporarily unavailable."},
        )


STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(
            status_code=404,
            content={"message": "Frontend assets not found."},
        )
    return FileResponse(str(index_file))
