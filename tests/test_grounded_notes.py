"""Tests for Phase B: chunking, FTS5 retrieval scoped to project & user, and grounded citations."""

from fastapi.testclient import TestClient

from core.db import SessionLocal, chunk_text, retrieve_project_chunks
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


def test_chunk_text_overlap():
    raw = "A" * 1600
    chunks = chunk_text(raw, size=800, overlap=100)
    assert len(chunks) == 3
    assert len(chunks[0]) == 800
    assert len(chunks[1]) == 800
    assert len(chunks[2]) == 200


def test_grounded_retrieval_scoped_to_project_and_user():
    u1 = _signup("g_u1@example.com")
    u2 = _signup("g_u2@example.com")
    try:
        p1 = u1.post(
            "/api/projects",
            json={"name": "OS Notes", "instructions": "", "grounded": True},
            headers=CSRF_HEADERS,
        ).json()
        p2 = u2.post(
            "/api/projects",
            json={"name": "DBMS Notes", "instructions": "", "grounded": True},
            headers=CSRF_HEADERS,
        ).json()

        f1 = u1.post(
            f"/api/projects/{p1['id']}/files",
            files={"file": ("os.txt", b"Bankers algorithm prevents deadlock using safe sequences.", "text/plain")},
            headers=CSRF_HEADERS,
        )
        assert f1.status_code == 200

        f2 = u2.post(
            f"/api/projects/{p2['id']}/files",
            files={"file": ("dbms.txt", b"B-Plus trees index database records efficiently.", "text/plain")},
            headers=CSRF_HEADERS,
        )
        assert f2.status_code == 200

        db = SessionLocal()
        res_p1 = retrieve_project_chunks(db, p1["id"], "deadlock safe sequences", limit=5)
        assert len(res_p1) == 1
        assert res_p1[0]["id"] == "S1"
        assert res_p1[0]["filename"] == "os.txt"
        assert "Bankers algorithm" in res_p1[0]["text"]

        # Project 1 cannot retrieve Project 2's chunks
        assert retrieve_project_chunks(db, p1["id"], "B-Plus trees", limit=5) == []
        db.close()

        # User 2 gets 404 on User 1's grounded project
        assert u2.get(f"/api/projects/{p1['id']}").status_code == 404
    finally:
        _cleanup("g_u1@example.com", "g_u2@example.com")
