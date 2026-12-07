"""Authentication, server-side sessions, rate limiting, CSRF, and strict ownership."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import re
import secrets
import time
from urllib.parse import urlparse
from authlib.integrations.starlette_client import OAuth
import bcrypt
from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    SESSION_COOKIE_NAME,
    SESSION_EXPIRY_DAYS,
    SESSION_SECRET,
)
from core.db import get_db
from core.models import User, UserSession, UserSettings

_serializer = URLSafeTimedSerializer(SESSION_SECRET, salt="percepta-session")
SESSION_MAX_AGE = 60 * 60 * 24 * SESSION_EXPIRY_DAYS
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# In-memory rate limiter: key -> list of attempt timestamps
_rate_buckets: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT_MAX = 5
RATE_LIMIT_WINDOW_SEC = 60.0


def build_oauth() -> OAuth:
    oauth = OAuth()
    if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET:
        oauth.register(
            name="google",
            client_id=GOOGLE_CLIENT_ID,
            client_secret=GOOGLE_CLIENT_SECRET,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={
                "scope": "openid email profile",
                "code_challenge_method": "S256",
            },
        )
    return oauth


oauth = build_oauth()


def check_rate_limit(ip: str, email: str) -> None:
    """Allow at most 5 auth attempts per minute per IP + email."""
    key = f"{ip}:{(email or '').strip().lower()}"
    now = time.monotonic()
    recent = [ts for ts in _rate_buckets[key] if now - ts < RATE_LIMIT_WINDOW_SEC]
    if len(recent) >= RATE_LIMIT_MAX:
        _rate_buckets[key] = recent
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait a minute and try again.")
    recent.append(now)
    _rate_buckets[key] = recent


def clear_rate_limits() -> None:
    """Clear rate limit state (used in tests)."""
    _rate_buckets.clear()


def verify_csrf(request: Request) -> None:
    """Require X-Requested-With and same-origin Origin/Referer on state-changing /api routes."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if not request.headers.get("X-Requested-With"):
        raise HTTPException(status_code=403, detail="Missing X-Requested-With header.")
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    if origin:
        req_host = (request.headers.get("Host") or "").split(":")[0].lower()
        orig_host = (urlparse(origin).hostname or "").lower()
        if req_host and orig_host and req_host != orig_host:
            if not ({req_host, orig_host} <= {"localhost", "127.0.0.1"}):
                raise HTTPException(status_code=403, detail="Cross-origin request rejected.")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def _is_localhost(request: Request) -> bool:
    host = (request.headers.get("Host") or "").split(":")[0].lower()
    return host in ("localhost", "127.0.0.1", "")


def create_server_session(request: Request, response: Response, db: Session, user_id: int) -> str:
    """Create a persistent server-side session and set a signed httpOnly cookie."""
    sid = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_EXPIRY_DAYS)
    db.add(UserSession(id=sid, user_id=user_id, revoked=False, expires_at=expires_at))
    db.commit()

    token = _serializer.dumps({"sid": sid, "uid": user_id})
    is_https = request.url.scheme == "https"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=is_https and not _is_localhost(request),
    )
    return sid


def revoke_current_session(request: Request, response: Response, db: Session) -> None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        try:
            data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
            sid = data.get("sid")
            if sid:
                sess = db.query(UserSession).filter(UserSession.id == sid).first()
                if sess:
                    sess.revoked = True
                    db.commit()
        except (BadSignature, SignatureExpired):
            pass
    response.delete_cookie(key=SESSION_COOKIE_NAME, samesite="lax")


def revoke_all_sessions(response: Response, db: Session, user_id: int) -> None:
    db.query(UserSession).filter(UserSession.user_id == user_id).update({"revoked": True})
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, samesite="lax")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Validate signed session cookie against the server-side sessions table."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
        sid = data.get("sid")
        uid = int(data.get("uid"))
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        return None

    sess = (
        db.query(UserSession)
        .filter(UserSession.id == sid, UserSession.user_id == uid, UserSession.revoked.is_(False))
        .first()
    )
    if not sess:
        return None
    exp = sess.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        return None
    return db.query(User).filter(User.id == uid).first()


def require_user(user: User | None = Depends(get_current_user)) -> User:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required.")
    return user


def get_owned_or_404(db: Session, model, item_id, user: User):
    """Fetch a resource only if owned by `user`; otherwise raise 404 (never 403)."""
    obj = db.query(model).filter(model.id == item_id, model.user_id == user.id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Not found.")
    return obj


def process_google_userinfo(db: Session, userinfo: dict) -> User:
    """Link or create a user from verified Google OIDC userinfo."""
    sub = userinfo.get("sub")
    email = (userinfo.get("email") or "").strip().lower()
    email_verified = bool(userinfo.get("email_verified"))
    name = (userinfo.get("name") or "").strip()
    picture = (userinfo.get("picture") or "").strip()

    if not sub or not email:
        raise HTTPException(status_code=400, detail="Incomplete Google profile.")
    if not email_verified:
        raise HTTPException(status_code=400, detail="Google email address is not verified.")

    # 1. Existing user linked by google_sub
    user = db.query(User).filter(User.google_sub == sub).first()
    if user:
        if picture and user.picture != picture:
            user.picture = picture
        if name and not user.name:
            user.name = name
        db.commit()
        return user

    # 2. Existing password account with the same verified email -> link identity
    user = db.query(User).filter(User.email == email).first()
    if user:
        user.google_sub = sub
        if picture:
            user.picture = picture
        if name and not user.name:
            user.name = name
        db.commit()
        return user

    # 3. Create new user + default settings
    user = User(
        email=email,
        name=name or email.split("@")[0],
        password_hash="",
        google_sub=sub,
        picture=picture,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.add(UserSettings(user_id=user.id))
    db.commit()
    return user
