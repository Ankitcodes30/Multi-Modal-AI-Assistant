"""Tests for Study Pack Pydantic validation, map-reduce, quiz attempts, and user isolation."""

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from core.db import SessionLocal
from core.models import User
from core.study_pack import StudyPackPayload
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


def test_study_pack_payload_validation_rejects_bad_answer_index():
    with pytest.raises(ValidationError):
        StudyPackPayload(
            title="OS",
            summary=["Point 1"],
            key_terms=[{"term": "Deadlock", "meaning": "Blocked state"}],
            flashcards=[{"front": "Q1", "back": "A1"}],
            mcqs=[{
                "question": "Pick one",
                "options": ["A", "B", "C", "D"],
                "answer_index": 4,
                "explanation": "Out of bounds",
            }],
        )


def test_study_pack_crud_quiz_and_isolation(monkeypatch):
    sample = StudyPackPayload(
        title="DBMS Normalization",
        summary=["1NF removes repeating groups", "2NF removes partial dependency"],
        key_terms=[{"term": "BCNF", "meaning": "Every determinant is a candidate key"}],
        flashcards=[{"front": "Define 3NF", "back": "No transitive dependency"}],
        mcqs=[{
            "question": "Which normal form removes partial dependency?",
            "options": ["1NF", "2NF", "3NF", "BCNF"],
            "answer_index": 1,
            "explanation": "2NF removes partial dependencies.",
        }],
        timestamps=[],
    )
    monkeypatch.setattr(server, "generate_study_pack_payload", lambda *a, **kw: sample)

    u1 = _signup("pack_u1@example.com")
    u2 = _signup("pack_u2@example.com")
    try:
        res = u1.post(
            "/api/study-packs",
            data={"source_type": "text", "text": "Normalization in DBMS removes redundancy." * 5},
            headers=CSRF_HEADERS,
        )
        assert res.status_code == 200
        pid = res.json()["id"]
        assert res.json()["title"] == "DBMS Normalization"

        # Quiz attempt
        qa = u1.post(
            f"/api/study-packs/{pid}/quiz-attempt",
            json={"score": 1, "total": 1},
            headers=CSRF_HEADERS,
        )
        assert qa.status_code == 200

        # Isolation: u2 gets 404
        assert u2.get(f"/api/study-packs/{pid}").status_code == 404
        assert u2.delete(f"/api/study-packs/{pid}", headers=CSRF_HEADERS).status_code == 404
        assert u2.post(f"/api/study-packs/{pid}/quiz-attempt", json={"score": 1, "total": 1}, headers=CSRF_HEADERS).status_code == 404

        assert u1.delete(f"/api/study-packs/{pid}", headers=CSRF_HEADERS).status_code == 200
    finally:
        _cleanup("pack_u1@example.com", "pack_u2@example.com")
