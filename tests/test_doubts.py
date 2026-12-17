"""Tests for Doubt Book CRUD, weak-topics, fallback classification, and user isolation."""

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


def test_doubts_crud_weak_topics_and_isolation(monkeypatch):
    def _fail_json(*_a, **_kw):
        raise ValueError("offline")

    monkeypatch.setattr(server, "generate_validated_json", _fail_json)

    u1 = _signup("doubt_u1@example.com")
    u2 = _signup("doubt_u2@example.com")
    try:
        # Fallback to General / Uncategorised on Gemini failure for unrecognized text
        r1 = u1.post(
            "/api/doubts",
            json={"question_text": "Random unknown question xyz?", "answer_text": "Sample answer xyz."},
            headers=CSRF_HEADERS,
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["subject"] == "General"
        assert d1["topic"] == "Uncategorised"
        assert d1["status"] == "open"

        # Update status/subject/topic
        p_res = u1.patch(
            f"/api/doubts/{d1['id']}",
            json={"status": "revisit", "subject": "OS", "topic": "Deadlocks"},
            headers=CSRF_HEADERS,
        )
        assert p_res.status_code == 200
        assert p_res.json()["status"] == "revisit"
        assert p_res.json()["topic"] == "Deadlocks"

        # Weak topics includes Deadlocks (status != understood)
        wt = u1.get("/api/doubts/weak-topics").json()
        assert wt[0]["topic"] == "Deadlocks"
        assert wt[0]["count"] == 1

        # Filter by status & query
        assert len(u1.get("/api/doubts?subject=OS&status=revisit&q=Sample").json()) == 1
        assert len(u1.get("/api/doubts?status=understood").json()) == 0

        # Cross-user isolation: user 2 gets 404 (never 403)
        assert u2.patch(f"/api/doubts/{d1['id']}", json={"status": "understood"}, headers=CSRF_HEADERS).status_code == 404
        assert u2.delete(f"/api/doubts/{d1['id']}", headers=CSRF_HEADERS).status_code == 404

        # Mark understood removes from weak-topics
        u1.patch(f"/api/doubts/{d1['id']}", json={"status": "understood"}, headers=CSRF_HEADERS)
        assert u1.get("/api/doubts/weak-topics").json() == []

        # Delete
        assert u1.delete(f"/api/doubts/{d1['id']}", headers=CSRF_HEADERS).status_code == 200
        assert u1.get("/api/doubts").json() == []
    finally:
        _cleanup("doubt_u1@example.com", "doubt_u2@example.com")
