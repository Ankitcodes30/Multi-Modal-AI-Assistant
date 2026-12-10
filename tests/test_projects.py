"""Tests for ChatGPT-style Project workflows: file deletion, chat move/remove, and role permissions."""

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


def test_project_file_delete_and_move_chat():
    owner = _signup("proj_owner@example.com")
    reader = _signup("proj_reader@example.com")
    try:
        # Create project
        p_res = owner.post(
            "/api/projects",
            json={"name": "Research", "instructions": "Be concise."},
            headers=CSRF_HEADERS,
        )
        assert p_res.status_code == 200
        pid = p_res.json()["id"]

        # Upload a project file
        f_res = owner.post(
            f"/api/projects/{pid}/files",
            files={"file": ("notes.txt", b"Project reference notes", "text/plain")},
            headers=CSRF_HEADERS,
        )
        assert f_res.status_code == 200
        fid = f_res.json()["id"]

        # Add read-only member
        m_res = owner.post(
            f"/api/projects/{pid}/members",
            json={"email": "proj_reader@example.com", "role": "read"},
            headers=CSRF_HEADERS,
        )
        assert m_res.status_code == 200

        # Read-only member cannot delete file
        r_del = reader.delete(f"/api/projects/{pid}/files/{fid}", headers=CSRF_HEADERS)
        assert r_del.status_code == 403

        # Create a general chat, move it into project, then remove it from project
        c_res = owner.post("/api/chats", json={"title": "General Chat"}, headers=CSRF_HEADERS)
        assert c_res.status_code == 200
        cid = c_res.json()["id"]

        mv_in = owner.patch(f"/api/chats/{cid}", json={"project_id": pid}, headers=CSRF_HEADERS)
        assert mv_in.status_code == 200
        assert owner.get(f"/api/chats/{cid}").json()["project_id"] == pid

        mv_out = owner.patch(f"/api/chats/{cid}", json={"project_id": None}, headers=CSRF_HEADERS)
        assert mv_out.status_code == 200
        assert owner.get(f"/api/chats/{cid}").json()["project_id"] is None

        # Owner deletes project file
        o_del = owner.delete(f"/api/projects/{pid}/files/{fid}", headers=CSRF_HEADERS)
        assert o_del.status_code == 200
        assert owner.get(f"/api/projects/{pid}").json()["files"] == []
    finally:
        _cleanup("proj_owner@example.com", "proj_reader@example.com")
