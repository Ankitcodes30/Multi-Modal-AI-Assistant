"""Tests for custom scikit-learn Doubt Subject Classifier and TF-IDF retrieval."""

from fastapi.testclient import TestClient

from core.db import SessionLocal
from core.ml_classifier import predict_doubt_subject, train_doubt_classifier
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


def test_train_and_predict_doubt_classifier(tmp_path):
    model_file = tmp_path / "doubt_clf.joblib"
    info = train_doubt_classifier(save_path=model_file)
    assert model_file.exists()
    assert info["accuracy"] >= 0.70

    subj_os, conf_os = predict_doubt_subject("Explain deadlock and Bankers algorithm in paging")
    assert subj_os == "Operating Systems"
    assert conf_os >= 0.20

    subj_db, _ = predict_doubt_subject("What is BCNF normalization and ACID transaction in SQL")
    assert subj_db == "DBMS"

    subj_phy, _ = predict_doubt_subject("State Gauss law in electrostatics and Faraday induction")
    assert subj_phy == "Physics"


def test_doubt_endpoint_uses_ml_subject_offline(monkeypatch):
    def _fail_json(*_a, **_kw):
        raise ValueError("offline")

    monkeypatch.setattr(server, "generate_validated_json", _fail_json)
    c = _signup("ml_doubt@example.com")
    try:
        r = c.post(
            "/api/doubts",
            json={
                "question_text": "Explain deadlock and semaphore in operating system",
                "answer_text": "Coffman four conditions cause deadlock.",
            },
            headers=CSRF_HEADERS,
        )
        assert r.status_code == 200
        assert r.json()["subject"] == "Operating Systems"
    finally:
        _cleanup("ml_doubt@example.com")
