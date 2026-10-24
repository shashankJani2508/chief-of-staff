"""Shared FastAPI dependencies: database session, signed session cookie, laptop-helper device token.

Session: a signed (itsdangerous) cookie `cos_session` = {"email", "epoch"}. It is HttpOnly,
SameSite=Lax and Secure when APP_BASE_URL is https. Bumping settings["session_epoch"] (logout,
"Delete all my data") invalidates every existing cookie.
"""

from __future__ import annotations

import hashlib
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import DEV_SESSION_SECRET, get_settings
from api.db import get_db
from api.models import DeviceToken, Setting, utcnow

COOKIE = "cos_session"

DB = Annotated[Session, Depends(get_db)]


def _serializer() -> URLSafeTimedSerializer:
    s = get_settings()
    secret = s.session_secret or (DEV_SESSION_SECRET if not s.is_prod else "")
    if not secret:
        raise RuntimeError("SESSION_SECRET must be set in production")
    return URLSafeTimedSerializer(secret, salt="cos-session")


def session_epoch(db: Session) -> int:
    row = db.get(Setting, "session_epoch")
    return int(row.value) if row and row.value is not None else 0


def bump_session_epoch(db: Session) -> None:
    row = db.get(Setting, "session_epoch")
    if row:
        row.value = int(row.value or 0) + 1
    else:
        db.add(Setting(key="session_epoch", value=1))


def set_session_cookie(response: Response, db: Session, email: str) -> None:
    s = get_settings()
    token = _serializer().dumps({"email": email.lower(), "epoch": session_epoch(db)})
    response.set_cookie(
        COOKIE, token, max_age=s.session_max_age_days * 86400, httponly=True, samesite="lax",
        secure=s.cookie_secure, path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


def current_email(request: Request, db: Session) -> str | None:
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    s = get_settings()
    try:
        data = _serializer().loads(raw, max_age=s.session_max_age_days * 86400)
    except BadSignature:
        return None
    email = str(data.get("email", "")).lower()
    if not s.allowed_email or email != s.allowed_email:
        return None
    if int(data.get("epoch", -1)) != session_epoch(db):
        return None
    return email


def require_user(request: Request, db: DB) -> str:
    email = current_email(request, db)
    if email is None:
        raise HTTPException(status_code=401, detail="Sign in required")
    return email


User = Annotated[str, Depends(require_user)]


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_device(db: DB, authorization: Annotated[str | None, Header()] = None) -> DeviceToken:
    """Laptop helper auth: `Authorization: Bearer <device token>`; revoked tokens get 401."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Device token required")
    token = authorization.split(" ", 1)[1].strip()
    row = db.scalars(select(DeviceToken).where(DeviceToken.token_hash == hash_token(token))).first()
    if row is None or row.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Device token invalid or revoked")
    row.last_used_at = utcnow()
    db.commit()
    return row


Device = Annotated[DeviceToken, Depends(require_device)]
