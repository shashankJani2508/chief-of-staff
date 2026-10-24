"""HTTP routes: sign in with Google (single allowed account), session, Google connection.

Only ALLOWED_EMAIL may sign in. Any other account gets 403 and nothing is stored: the token row is
written only after the ID token has been verified and the email matched.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from api import auth_google
from api.config import get_settings
from api.deps import DB, User, bump_session_epoch, clear_session_cookie, current_email, set_session_cookie
from api.google_client import get_token_row
from api.models import OAuthToken

log = logging.getLogger("cos.auth")

router = APIRouter()


def _set_oauth_cookie(resp: Any, value: str) -> None:
    resp.set_cookie(
        auth_google.OAUTH_COOKIE, value, max_age=auth_google.OAUTH_COOKIE_MAX_AGE, httponly=True,
        samesite="lax", secure=get_settings().cookie_secure, path="/api/auth",
    )


def _clear_oauth_cookie(resp: Any) -> None:
    resp.delete_cookie(auth_google.OAUTH_COOKIE, path="/api/auth")


def _app_url(path: str) -> str:
    return get_settings().app_base_url.rstrip("/") + path


@router.get("/api/auth/login")
def login() -> RedirectResponse:
    s = get_settings()
    if not (s.google_client_id and s.google_client_secret):
        raise HTTPException(status_code=503, detail="Google sign-in is not set up. See docs/GOOGLE_SETUP.md")
    url, cookie = auth_google.start_login()
    resp = RedirectResponse(url, status_code=302)
    _set_oauth_cookie(resp, cookie)
    return resp


def _store_token(db: Session, tok: auth_google.TokenResult, email: str) -> None:
    row = get_token_row(db)
    if row is None:
        if not tok.refresh_token:
            log.warning("google returned no refresh token and none is stored")
            return
        row = OAuthToken(provider="google", refresh_token=tok.refresh_token, scopes=[])
        db.add(row)
    elif tok.refresh_token:
        row.refresh_token = tok.refresh_token  # else keep the existing one
    row.access_token = tok.access_token
    row.expiry = tok.expiry
    row.scopes = list(tok.scopes)
    row.account_email = email


@router.get("/api/auth/callback", response_model=None)
def callback(
    request: Request, db: DB, code: str | None = None, state: str | None = None, error: str | None = None,
) -> RedirectResponse | JSONResponse:
    if error:
        resp: RedirectResponse | JSONResponse = RedirectResponse(_app_url("/login?error=denied"), status_code=303)
        _clear_oauth_cookie(resp)
        return resp
    try:
        verifier = auth_google.read_state_cookie(request.cookies.get(auth_google.OAUTH_COOKIE), state)
    except auth_google.OAuthStateError:
        raise HTTPException(status_code=400, detail="Sign-in expired. Please try again.") from None
    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing authorization code")
    try:
        tok = auth_google.exchange_code(code, state, verifier)
        claims = auth_google.verify_id_token(tok.id_token)
    except Exception as exc:  # noqa: BLE001 (content-free: exception type only)
        log.warning("google callback failed type=%s", type(exc).__name__)
        resp = RedirectResponse(_app_url("/login?error=google"), status_code=303)
        _clear_oauth_cookie(resp)
        return resp
    email = auth_google.email_allowed(claims)
    if email is None:
        log.warning("sign-in refused: account not allowed")
        resp = JSONResponse({"detail": "This Google account is not allowed."}, status_code=403)
        _clear_oauth_cookie(resp)
        return resp
    _store_token(db, tok, email)
    db.commit()
    resp = RedirectResponse(_app_url("/today"), status_code=303)
    set_session_cookie(resp, db, email)
    _clear_oauth_cookie(resp)
    return resp


@router.get("/api/auth/me")
def me(request: Request, db: DB) -> dict[str, Any]:
    s = get_settings()
    email = current_email(request, db)
    row = get_token_row(db) if email else None
    return {
        "signed_in": email is not None,
        "email": email,
        "google_connected": row is not None,
        "scopes": list(row.scopes or []) if row else [],
        "dev_login_available": bool(s.is_dev and s.dev_login),
        "google_configured": bool(s.google_client_id and s.google_client_secret),
    }


@router.post("/api/auth/logout")
def logout(request: Request, db: DB) -> JSONResponse:
    if current_email(request, db) is not None:
        bump_session_epoch(db)  # signs out every device (single user)
        db.commit()
    resp = JSONResponse({"ok": True})
    clear_session_cookie(resp)
    return resp


@router.post("/api/auth/disconnect-google")
def disconnect_google(user: User, db: DB) -> dict[str, Any]:
    row = get_token_row(db)
    revoked = False
    if row is not None:
        revoked = auth_google.revoke_token(row.refresh_token)
        db.delete(row)
        db.commit()
    return {"ok": True, "revoked": revoked}


@router.post("/api/auth/dev-login")
def dev_login(db: DB) -> JSONResponse:
    s = get_settings()
    if not (s.is_dev and s.dev_login and s.allowed_email):
        raise HTTPException(status_code=404, detail="Not Found")
    resp = JSONResponse({"ok": True, "email": s.allowed_email})
    set_session_cookie(resp, db, s.allowed_email)
    return resp
