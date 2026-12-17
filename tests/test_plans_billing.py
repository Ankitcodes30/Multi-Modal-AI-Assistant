"""Tests for plan limits, monthly reset, Razorpay signature verification, demo billing, and weekly stats."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from fastapi.testclient import TestClient

from core.db import SessionLocal
from core.models import User, UserSettings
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


def test_plan_limit_enforcement_and_monthly_reset():
    c = _signup("plan_u1@example.com")
    try:
        db = SessionLocal()
        u = db.query(User).filter(User.email == "plan_u1@example.com").first()
        st = db.query(UserSettings).filter(UserSettings.user_id == u.id).first()
        st.tokens_used = 100000
        st.token_limit = 100000
        st.tokens_reset_at = datetime.now(timezone.utc) + timedelta(days=10)
        db.commit()
        db.close()

        # Next study pack request blocked with limit_reached
        r = c.post(
            "/api/study-packs",
            data={"source_type": "text", "text": "Some notes that are long enough to test limit." * 3},
            headers=CSRF_HEADERS,
        )
        assert r.status_code == 429
        assert r.json()["code"] == "limit_reached"

        # Simulate past reset date -> tokens_used resets to 0
        db = SessionLocal()
        u = db.query(User).filter(User.email == "plan_u1@example.com").first()
        st = db.query(UserSettings).filter(UserSettings.user_id == u.id).first()
        st.tokens_reset_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        db.close()

        settings_res = c.get("/api/settings").json()
        assert settings_res["tokens_used"] == 0
    finally:
        _cleanup("plan_u1@example.com")


def test_billing_verify_signature_and_demo_upgrade_flag(monkeypatch):
    c = _signup("bill_u1@example.com")
    try:
        # DEMO_BILLING unset -> 404
        monkeypatch.delenv("DEMO_BILLING", raising=False)
        assert c.post("/api/billing/demo-upgrade", headers=CSRF_HEADERS).status_code == 404

        # Bad Razorpay signature rejected
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "test_secret_123")
        bad = c.post(
            "/api/billing/verify",
            json={
                "razorpay_order_id": "order_1",
                "razorpay_payment_id": "pay_1",
                "razorpay_signature": "bad_sig",
            },
            headers=CSRF_HEADERS,
        )
        assert bad.status_code == 400

        # Valid Razorpay signature upgrades to pro
        sig = hmac.new(b"test_secret_123", b"order_1|pay_1", hashlib.sha256).hexdigest()
        ok = c.post(
            "/api/billing/verify",
            json={
                "razorpay_order_id": "order_1",
                "razorpay_payment_id": "pay_1",
                "razorpay_signature": sig,
            },
            headers=CSRF_HEADERS,
        )
        assert ok.status_code == 200
        assert ok.json()["plan"] == "pro"
        assert c.get("/api/settings").json()["plan"] == "pro"

        # Weekly stats endpoint works
        st = c.get("/api/me/stats")
        assert st.status_code == 200
        assert "streak" in st.json()
    finally:
        _cleanup("bill_u1@example.com")
