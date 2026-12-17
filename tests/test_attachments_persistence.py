"""Tests for persistent chat attachments (image, PDF, voice) across reloads."""

from fastapi.testclient import TestClient

from core.db import SessionLocal
from core.models import User
import server

CSRF_HEADERS = {"X-Requested-With": "Percepta"}


def _signup(email: str) -> TestClient:
    db = SessionLocal()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        db.delete(existing)
        db.commit()
    db.close()

    client = TestClient(server.app)
    res = client.post(
        "/api/auth/signup",
        json={"email": email, "name": email.split("@")[0], "password": "Password123!"},
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 200
    return client


def _cleanup(*emails: str):
    db = SessionLocal()
    for em in emails:
        u = db.query(User).filter(User.email == em).first()
        if u:
            db.delete(u)
    db.commit()
    db.close()


def test_chat_attachments_persist_and_serve_inline():
    u1 = _signup("att_u1@example.com")
    u2 = _signup("att_u2@example.com")
    try:
        # Upload image, pdf, and wav voice
        up_img = u1.post(
            "/api/files/upload",
            files={"file": ("snap.jpg", b"FAKEJPG", "image/jpeg")},
            headers=CSRF_HEADERS,
        )
        up_pdf = u1.post(
            "/api/files/upload",
            files={"file": ("notes.pdf", b"%PDF-1.4 fake", "application/pdf")},
            headers=CSRF_HEADERS,
        )
        up_aud = u1.post(
            "/api/files/upload",
            files={"file": ("voice.wav", b"RIFFfakewav", "audio/wav")},
            headers=CSRF_HEADERS,
        )
        assert up_img.status_code == 200
        assert up_pdf.status_code == 200
        assert up_aud.status_code == 200

        atts = [
            {"type": "image", "file_id": up_img.json()["id"], "name": "snap.jpg"},
            {"type": "file", "file_id": up_pdf.json()["id"], "name": "notes.pdf", "ext": "pdf"},
            {"type": "audio", "file_id": up_aud.json()["id"], "name": "voice.wav"},
        ]

        chat = u1.post("/api/chats", json={"title": "With Attachments"}, headers=CSRF_HEADERS).json()
        save_msg = u1.post(
            f"/api/chats/{chat['id']}/messages",
            json={"role": "user", "content": "Check these", "has_image": True, "attachments": atts},
            headers=CSRF_HEADERS,
        )
        assert save_msg.status_code == 200

        # Reload chat -> attachments come back intact
        fetched = u1.get(f"/api/chats/{chat['id']}").json()
        assert len(fetched["messages"][0]["attachments"]) == 3
        assert fetched["messages"][0]["attachments"][1]["name"] == "notes.pdf"

        # Inline preview headers on /api/files/{id}
        pdf_res = u1.get(f"/api/files/{up_pdf.json()['id']}")
        assert pdf_res.status_code == 200
        assert "inline" in (pdf_res.headers.get("content-disposition") or "").lower()

        # Cross-user isolation
        assert u2.get(f"/api/files/{up_pdf.json()['id']}").status_code == 404
    finally:
        _cleanup("att_u1@example.com", "att_u2@example.com")
