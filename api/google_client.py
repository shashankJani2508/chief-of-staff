"""Google API access from the stored (encrypted) refresh token. Official libraries only:
google-auth (Credentials) + google-api-python-client (discovery `build`).

    from api.google_client import google_service, GoogleNotConnected
    gmail = google_service(db, "gmail", "v1")      # read-only scope
    drive = google_service(db, "drive", "v3")      # read-only scope
    cal   = google_service(db, "calendar", "v3")   # events read/write

Raises GoogleNotConnected when Shashank hasn't connected Google yet (Settings shows "Connect Google").
Tests must monkeypatch `google_service` — never call Google from tests.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import OAuthToken, utcnow

TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105 (public endpoint, not a secret)


class GoogleNotConnected(RuntimeError):
    pass


def get_token_row(db: Session) -> OAuthToken | None:
    return db.scalars(select(OAuthToken).where(OAuthToken.provider == "google")).first()


def get_credentials(db: Session) -> Any:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    row = get_token_row(db)
    if row is None:
        raise GoogleNotConnected("Google is not connected")
    s = get_settings()
    creds = Credentials(
        token=row.access_token,
        refresh_token=row.refresh_token,
        token_uri=TOKEN_URI,
        client_id=s.google_client_id,
        client_secret=s.google_client_secret,
        scopes=list(row.scopes or []),
        expiry=row.expiry.replace(tzinfo=None) if row.expiry else None,  # google-auth expects naive UTC
    )
    if not creds.valid:
        creds.refresh(Request())
        row.access_token = creds.token
        row.expiry = creds.expiry.replace(tzinfo=utcnow().tzinfo) if creds.expiry else None
        db.flush()
    return creds


def google_service(db: Session, api: str, version: str) -> Any:
    from googleapiclient.discovery import build

    return build(api, version, credentials=get_credentials(db), cache_discovery=False)


def has_scope(db: Session, scope: str) -> bool:
    row = get_token_row(db)
    return bool(row and scope in (row.scopes or []))
