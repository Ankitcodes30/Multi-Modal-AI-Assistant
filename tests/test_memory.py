"""Tests for ChatGPT-style persistent Memory CRUD, operations, system prompt injection, and isolation."""

from fastapi.testclient import TestClient

from core.db import SessionLocal
from core.memory import MemoryOperation, apply_memory_operations
from core.models import User
from core.personas import get_system_instruction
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


def test_memory_crud_and_isolation():
    u1 = _signup("mem_u1@example.com")
    u2 = _signup("mem_u2@example.com")
    try:
        r = u1.post("/api/memories", json={"content": "User is preparing for JEE 2027"}, headers=CSRF_HEADERS)
        assert r.status_code == 200
        mid = r.json()["id"]

        assert len(u1.get("/api/memories").json()) == 1

        up = u1.patch(f"/api/memories/{mid}", json={"content": "User is preparing for GATE CS"}, headers=CSRF_HEADERS)
        assert up.status_code == 200
        assert "GATE CS" in up.json()["content"]

        # Isolation: u2 gets 404
        assert u2.patch(f"/api/memories/{mid}", json={"content": "Hacked"}, headers=CSRF_HEADERS).status_code == 404
        assert u2.delete(f"/api/memories/{mid}", headers=CSRF_HEADERS).status_code == 404

        assert u1.delete(f"/api/memories/{mid}", headers=CSRF_HEADERS).status_code == 200
        assert u1.get("/api/memories").json() == []
    finally:
        _cleanup("mem_u1@example.com", "mem_u2@example.com")


def test_apply_memory_operations_and_prompt_injection():
    _signup("mem_ops@example.com")
    try:
        db = SessionLocal()
        u = db.query(User).filter(User.email == "mem_ops@example.com").first()
        added = apply_memory_operations(
            db,
            u.id,
            [
                MemoryOperation(action="add", content="User prefers Hinglish explanations"),
                MemoryOperation(action="add", content="User prefers Hinglish explanations"),
            ],
        )
        assert len(added) == 1
        mid = added[0]["id"]

        updated = apply_memory_operations(
            db,
            u.id,
            [MemoryOperation(action="update", id=mid, content="User prefers short English answers")],
        )
        assert len(updated) == 1
        assert updated[0]["action"] == "updated"

        sys_prompt = get_system_instruction("General", memories=[updated[0]["content"]])
        assert "User prefers short English answers" in sys_prompt

        deleted = apply_memory_operations(db, u.id, [MemoryOperation(action="delete", id=mid)])
        assert len(deleted) == 1
        assert deleted[0]["action"] == "deleted"
        db.close()
    finally:
        _cleanup("mem_ops@example.com")
