"""Google sign-in + connection: the OAuth 2.0 web-server flow with PKCE, on ONE consent screen.

Why one flow for both: Case 4 asks for every Google scope on one consent screen, so signing in also
connects Gmail (read-only), Drive (read-only) and Calendar (events). Verified against the installed
google-auth-oauthlib 1.5.0 (`Flow.authorization_url` auto-generates a 128-char PKCE code_verifier and
sends an S256 challenge; `fetch_token` sends the verifier) and the official docs:
https://developers.google.com/identity/protocols/oauth2/web-server (access_type=offline, prompt=consent,
include_granted_scopes=true; a refresh token is only returned on the first authorization unless
prompt=consent; revoke = POST https://oauth2.googleapis.com/revoke, form body `token=`).

The route module calls these through the module (`auth_google.exchange_code(...)`) so tests can
monkeypatch the network calls. Tokens are never logged.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
from itsdangerous import BadSignature, URLSafeTimedSerializer

from api.config import DEV_SESSION_SECRET, get_settings
from api.google_client import TOKEN_URI

log = logging.getLogger("cos.auth")

AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
REVOKE_URI = "https://oauth2.googleapis.com/revoke"
OAUTH_COOKIE = "cos_oauth"
OAUTH_COOKIE_MAX_AGE = 600  # seconds: the consent screen must be finished within 10 minutes

# Google may return the granted scopes in a different order / with include_granted_scopes extras;
# oauthlib would otherwise raise "Scope has changed". We check the granted scopes ourselves.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


class OAuthStateError(ValueError):
    pass


@dataclass
class TokenResult:
    id_token: str
    refresh_token: str | None
    access_token: str | None
    expiry: datetime | None
    scopes: list[str] = field(default_factory=list)


def redirect_uri() -> str:
    return get_settings().app_base_url.rstrip("/") + "/api/auth/callback"


def _client_config() -> dict[str, Any]:
    s = get_settings()
    return {
        "web": {
            "client_id": s.google_client_id,
            "client_secret": s.google_client_secret,
            "auth_uri": AUTH_URI,
            "token_uri": TOKEN_URI,
            "redirect_uris": [redirect_uri()],
        }
    }


def _flow(state: str | None = None, code_verifier: str | None = None) -> Any:
    from google_auth_oauthlib.flow import Flow

    return Flow.from_client_config(
        _client_config(),
        scopes=get_settings().google_scopes(),
        state=state,
        code_verifier=code_verifier,
        redirect_uri=redirect_uri(),
    )


def _state_serializer() -> URLSafeTimedSerializer:
    s = get_settings()
    secret = s.session_secret or (DEV_SESSION_SECRET if not s.is_prod else "")
    if not secret:
        raise RuntimeError("SESSION_SECRET must be set in production")
    return URLSafeTimedSerializer(secret, salt="cos-oauth-state")


def start_login() -> tuple[str, str]:
    """Returns (Google consent URL, signed cookie value holding state + PKCE verifier)."""
    flow = _flow()
    url, state = flow.authorization_url(
        access_type="offline", prompt="consent", include_granted_scopes="true"
    )
    cookie = _state_serializer().dumps({"state": state, "cv": flow.code_verifier})
    return str(url), cookie


def read_state_cookie(raw: str | None, state: str | None) -> str:
    """Checks the callback's state against the cookie; returns the PKCE code_verifier."""
    if not raw or not state:
        raise OAuthStateError("missing state")
    try:
        data = _state_serializer().loads(raw, max_age=OAUTH_COOKIE_MAX_AGE)
    except BadSignature as exc:
        raise OAuthStateError("bad state cookie") from exc
    if data.get("state") != state or not data.get("cv"):
        raise OAuthStateError("state mismatch")
    return str(data["cv"])


def _scopes(raw: Any) -> list[str]:
    if isinstance(raw, str):
        return raw.split()
    if isinstance(raw, list | tuple):
        return [str(x) for x in raw]
    return []


def exchange_code(code: str, state: str, code_verifier: str) -> TokenResult:
    """Network call to Google's token endpoint (monkeypatched in tests)."""
    flow = _flow(state=state, code_verifier=code_verifier)
    token = flow.fetch_token(code=code)
    creds = flow.credentials
    expiry = creds.expiry.replace(tzinfo=UTC) if creds.expiry else None  # google-auth: naive UTC
    return TokenResult(
        id_token=str(token.get("id_token") or creds.id_token or ""),
        refresh_token=creds.refresh_token,
        access_token=creds.token,
        expiry=expiry,
        scopes=_scopes(token.get("scope")) or list(get_settings().google_scopes()),
    )


def verify_id_token(raw: str) -> dict[str, Any]:
    """Verifies signature, issuer, expiry and audience (= our client id). Monkeypatched in tests."""
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    claims = id_token.verify_oauth2_token(raw, Request(), audience=get_settings().google_client_id)
    return dict(claims)


def email_allowed(claims: dict[str, Any]) -> str | None:
    """The lower-cased email when it is verified and equals ALLOWED_EMAIL, else None."""
    allowed = get_settings().allowed_email
    email = str(claims.get("email", "")).strip().lower()
    verified = claims.get("email_verified") in (True, "true", "True")
    if not allowed or not verified or email != allowed:
        return None
    return email


def revoke_token(token: str) -> bool:
    """Best-effort revoke at Google. Returns True on HTTP 200. Never raises."""
    try:
        resp = httpx.post(
            REVOKE_URI,
            data={"token": token},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10.0,
        )
        log.info("google revoke status=%s", resp.status_code)
        return resp.status_code == 200
    except Exception as exc:  # noqa: BLE001 (revocation must never block disconnect / delete-all)
        log.warning("google revoke failed type=%s", type(exc).__name__)
        return False
