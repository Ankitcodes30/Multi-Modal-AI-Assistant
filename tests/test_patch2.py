"""Patch 2 tests: Google OAuth linking, rate limit, sessions, strict isolation, FTS5, i18n, deletion."""

import json
from pathlib import Path
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from config import UPLOADS_DIR
from core.auth import clear_rate_limits, process_google_userinfo
from core.db import SessionLocal
from core.models import Chat, Message, Project, UploadedFile, User
import server

CSRF_HEADERS = {"X-Requested-With": "Percepta"}


@pytest.fixture(autouse=True)
def _clean_rate_limits():
    clear_rate_limits()
    yield
    clear_rate_limits()


def _signup_client(email: str, password: str = "Password123!") -> TestClient:
    db = SessionLocal()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        db.delete(existing)
        db.commit()
    db.close()

    c = TestClient(server.app)
    res = c.post(
        "/api/auth/signup",
        json={"email": email, "name": email.split("@")[0], "password": password},
        headers=CSRF_HEADERS,
    )
    assert res.status_code == 200
    return c


def test_google_userinfo_new_link_and_unverified():
    db = SessionLocal()
    try:
        # Unverified email rejected
        with pytest.raises(HTTPException) as exc:
            process_google_userinfo(
                db,
                {"sub": "sub_unv", "email": "unv@example.com", "email_verified": False},
            )
        assert exc.value.status_code == 400

        # New Google user created
        u1 = process_google_userinfo(
            db,
            {"sub": "sub_1", "email": "gnew@example.com", "email_verified": True, "name": "G New"},
        )
        assert u1.google_sub == "sub_1"

        # Existing password user linked by verified email (no duplicate)
        c = _signup_client("linkme@example.com")
        assert c.get("/api/auth/me").json()["authenticated"] is True
        u_linked = process_google_userinfo(
            db,
            {"sub": "sub_linked", "email": "linkme@example.com", "email_verified": True, "name": "Linked"},
        )
        assert u_linked.email == "linkme@example.com"
        assert db.query(User).filter(User.email == "linkme@example.com").count() == 1
    finally:
        # Cleanup test users
        for em in ("gnew@example.com", "linkme@example.com"):
            u = db.query(User).filter(User.email == em).first()
            if u:
                db.delete(u)
        db.commit()
        db.close()


def test_generic_login_error_and_rate_limit():
    _signup_client("ratetest@example.com")
    clear_rate_limits()

    c = TestClient(server.app)
    r_bad_email = c.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "Password123!"},
        headers=CSRF_HEADERS,
    )
    r_bad_pw = c.post(
        "/api/auth/login",
        json={"email": "ratetest@example.com", "password": "WrongPassword!"},
        headers=CSRF_HEADERS,
    )
    assert r_bad_email.status_code == 401
    assert r_bad_pw.status_code == 401
    assert r_bad_email.json()["message"] == r_bad_pw.json()["message"] == "Incorrect email or password."

    # Exhaust 5 attempts/min on same IP + email
    for _ in range(4):
        c.post(
            "/api/auth/login",
            json={"email": "ratetest@example.com", "password": "WrongPassword!"},
            headers=CSRF_HEADERS,
        )
    r_limited = c.post(
        "/api/auth/login",
        json={"email": "ratetest@example.com", "password": "WrongPassword!"},
        headers=CSRF_HEADERS,
    )
    assert r_limited.status_code == 429

    # Cleanup
    db = SessionLocal()
    u = db.query(User).filter(User.email == "ratetest@example.com").first()
    if u:
        db.delete(u)
        db.commit()
    db.close()


def test_session_invalidation_on_logout():
    c = _signup_client("logout@example.com")
    assert c.get("/api/auth/me").json()["authenticated"] is True
    c.post("/api/auth/logout", headers=CSRF_HEADERS)
    assert c.get("/api/auth/me").json()["authenticated"] is False

    db = SessionLocal()
    u = db.query(User).filter(User.email == "logout@example.com").first()
    if u:
        db.delete(u)
        db.commit()
    db.close()


def test_cross_user_isolation_and_fts_search():
    c_a = _signup_client("usera@example.com")
    c_b = _signup_client("userb@example.com")

    # User A creates chat, message, project, file, and updates settings
    chat_a = c_a.post("/api/chats", json={"title": "Secret Alpha"}, headers=CSRF_HEADERS).json()
    c_a.post(
        f"/api/chats/{chat_a['id']}/messages",
        json={"role": "user", "content": "Quantum pineapple recipe"},
        headers=CSRF_HEADERS,
    )
    proj_a = c_a.post("/api/projects", json={"name": "Proj Alpha"}, headers=CSRF_HEADERS).json()
    file_a = c_a.post(
        "/api/files/upload",
        files={"file": ("secret.txt", b"top secret", "text/plain")},
        headers=CSRF_HEADERS,
    ).json()
    c_a.patch("/api/settings", json={"ui_lang": "hi"}, headers=CSRF_HEADERS)

    # User B gets 404 on User A's resources
    assert c_b.get(f"/api/chats/{chat_a['id']}").status_code == 404
    assert c_b.get(f"/api/projects/{proj_a['id']}").status_code == 404
    assert c_b.get(f"/api/files/{file_a['id']}").status_code == 404
    assert c_b.get("/api/settings").json()["ui_lang"] == "en"

    # FTS5 search returns User A's message only to User A, never to User B
    res_a = c_a.get("/api/search?q=pineapple").json()
    res_b = c_b.get("/api/search?q=pineapple").json()
    assert len(res_a) == 1
    assert res_a[0]["chat_id"] == chat_a["id"]
    assert res_b == []

    # Account deletion removes all rows and files
    del_res = c_a.request(
        "DELETE",
        "/api/account",
        json={"email": "usera@example.com"},
        headers=CSRF_HEADERS,
    )
    assert del_res.status_code == 200
    assert c_a.get("/api/auth/me").json()["authenticated"] is False

    db = SessionLocal()
    assert db.query(User).filter(User.email == "usera@example.com").first() is None
    assert db.query(Chat).filter(Chat.id == chat_a["id"]).first() is None
    assert db.query(Project).filter(Project.id == proj_a["id"]).first() is None
    assert db.query(UploadedFile).filter(UploadedFile.id == file_a["id"]).first() is None
    u_b = db.query(User).filter(User.email == "userb@example.com").first()
    if u_b:
        db.delete(u_b)
        db.commit()
    db.close()


def test_i18n_files_have_identical_keys():
    en = json.loads(Path("static/i18n/en.json").read_text(encoding="utf-8"))
    hi = json.loads(Path("static/i18n/hi.json").read_text(encoding="utf-8"))
    assert set(en.keys()) == set(hi.keys())
    assert len(en) > 0


def test_image_generation_endpoint(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        server.PROVIDERS["gemini"],
        "generate_image",
        lambda prompt: (b"fakepng", "image/png", "Generated"),
    )
    c = TestClient(server.app)
    res = c.post("/api/image/generate", json={"prompt": "a red circle"}, headers=CSRF_HEADERS)
    assert res.status_code == 200
    assert res.json()["image_data_url"].startswith("data:image/png;base64,")
