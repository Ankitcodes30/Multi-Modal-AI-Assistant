"""Tests for SM-2 scheduling, flashcards CRUD/dedup, stats/streak, and user isolation."""

from datetime import date, timedelta
from fastapi.testclient import TestClient

from core.db import SessionLocal
from core.models import User
from core.srs import schedule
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


def test_srs_schedule_sm2():
    today = date(2026, 12, 14)
    # First Good -> interval 1, reps 1
    s1 = schedule({"ease": 2.5, "interval_days": 0, "repetitions": 0}, 2, today=today)
    assert s1["interval_days"] == 1
    assert s1["repetitions"] == 1
    assert s1["due_on"] == today + timedelta(days=1)

    # Second Good -> interval 3, reps 2
    s2 = schedule(s1, 2, today=today)
    assert s2["interval_days"] == 3
    assert s2["repetitions"] == 2

    # Third Good -> round(3 * 2.5) = 8
    s3 = schedule(s2, 2, today=today)
    assert s3["interval_days"] == 8

    # Easy -> bonus x1.3 and ease +0.15
    se = schedule(s2, 3, today=today)
    assert se["ease"] == 2.65
    assert se["interval_days"] == 10

    # Again -> resets reps to 0, interval 1, ease -0.2 (floored at 1.3)
    sa = schedule({"ease": 1.35, "interval_days": 10, "repetitions": 4}, 0, today=today)
    assert sa["repetitions"] == 0
    assert sa["interval_days"] == 1
    assert sa["ease"] == 1.3


def test_flashcards_dedup_grade_stats_and_isolation():
    u1 = _signup("rev_u1@example.com")
    u2 = _signup("rev_u2@example.com")
    try:
        r1 = u1.post(
            "/api/flashcards",
            json={
                "cards": [
                    {"front": "What is ACID?", "back": "Atomicity, Consistency, Isolation, Durability"},
                    {"front": "What is ACID?", "back": "Atomicity, Consistency, Isolation, Durability"},
                ]
            },
            headers=CSRF_HEADERS,
        )
        assert r1.status_code == 200
        assert r1.json()["added"] == 1

        today_res = u1.get("/api/revise/today").json()
        assert today_res["counts"]["due"] == 1
        cid = today_res["cards"][0]["id"]

        # Grade Good
        gr = u1.post(f"/api/revise/{cid}/grade", json={"grade": 2}, headers=CSRF_HEADERS)
        assert gr.status_code == 200
        assert gr.json()["interval_days"] == 1

        stats = u1.get("/api/revise/stats").json()
        assert stats["reviewed_today"] == 1
        assert stats["streak"] == 1
        assert stats["retention"] == 100

        # Isolation: u2 gets 404
        assert u2.post(f"/api/revise/{cid}/grade", json={"grade": 2}, headers=CSRF_HEADERS).status_code == 404
        assert u2.patch(f"/api/flashcards/{cid}", json={"front": "X"}, headers=CSRF_HEADERS).status_code == 404
        assert u2.delete(f"/api/flashcards/{cid}", headers=CSRF_HEADERS).status_code == 404
    finally:
        _cleanup("rev_u1@example.com", "rev_u2@example.com")
