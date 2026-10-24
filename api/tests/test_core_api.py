"""core-api: Google sign-in allowlist, items dismiss/restore, Deleted items, settings status,
delete-all and push. No network: the token exchange, ID-token check, revoke and webpush are faked."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text

from api import auth_google
from api.config import get_settings
from api.deps import COOKIE
from api.models import Item, OAuthToken, PushSubscription, utcnow
from api.tests.conftest import TEST_EMAIL


def _fake_google(monkeypatch: pytest.MonkeyPatch, email: str, refresh: str | None = "1//refresh-secret") -> None:
    def exchange(code: str, state: str, verifier: str) -> auth_google.TokenResult:
        assert code == "the-code" and verifier
        return auth_google.TokenResult(
            id_token="id-token", refresh_token=refresh, access_token="ya29.access", expiry=None,
            scopes=get_settings().google_scopes(),
        )

    monkeypatch.setattr(auth_google, "exchange_code", exchange)
    monkeypatch.setattr(auth_google, "verify_id_token", lambda raw: {"email": email, "email_verified": True})
    monkeypatch.setattr(auth_google, "revoke_token", lambda token: True)


def _start_login(client: Any) -> str:
    r = client.get("/api/auth/login", follow_redirects=False)
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith("https://accounts.google.com/o/oauth2/v2/auth")
    for part in ("access_type=offline", "prompt=consent", "include_granted_scopes=true",
                 "code_challenge_method=S256", "gmail.readonly", "drive.readonly", "calendar.events"):
        assert part in loc
    assert "gmail.send" not in loc and "gmail.compose" not in loc
    return loc.split("state=", 1)[1].split("&", 1)[0]


def test_login_rejects_other_email_and_stores_nothing(client, db, monkeypatch) -> None:
    _fake_google(monkeypatch, "someone.else@example.test")
    state = _start_login(client)
    r = client.get(f"/api/auth/callback?code=the-code&state={state}", follow_redirects=False)
    assert r.status_code == 403
    assert db.query(OAuthToken).count() == 0
    assert COOKIE not in r.cookies
    assert client.get("/api/auth/me").json()["signed_in"] is False


def test_login_rejects_unverified_email(client, db, monkeypatch) -> None:
    _fake_google(monkeypatch, TEST_EMAIL)
    monkeypatch.setattr(auth_google, "verify_id_token", lambda raw: {"email": TEST_EMAIL, "email_verified": False})
    state = _start_login(client)
    assert client.get(f"/api/auth/callback?code=the-code&state={state}", follow_redirects=False).status_code == 403
    assert db.query(OAuthToken).count() == 0


def test_callback_bad_state_is_400(client, monkeypatch) -> None:
    _fake_google(monkeypatch, TEST_EMAIL)
    _start_login(client)
    assert client.get("/api/auth/callback?code=the-code&state=forged", follow_redirects=False).status_code == 400


def test_login_accepts_allowed_email_and_encrypts_token(client, db, monkeypatch) -> None:
    _fake_google(monkeypatch, TEST_EMAIL.upper())
    state = _start_login(client)
    r = client.get(f"/api/auth/callback?code=the-code&state={state}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/today")
    assert COOKIE in r.cookies
    raw_refresh, raw_access = db.execute(text("SELECT refresh_token, access_token FROM oauth_tokens")).one()
    assert "refresh-secret" not in raw_refresh and raw_refresh.startswith("gAAAAA")
    assert "ya29" not in raw_access
    row = db.query(OAuthToken).one()
    assert row.refresh_token == "1//refresh-secret" and row.account_email == TEST_EMAIL
    me = client.get("/api/auth/me").json()
    assert me["signed_in"] and me["email"] == TEST_EMAIL and me["google_connected"]


def test_relogin_without_refresh_token_keeps_existing(client, db, monkeypatch) -> None:
    db.add(OAuthToken(provider="google", refresh_token="old-refresh", scopes=[]))
    db.commit()
    _fake_google(monkeypatch, TEST_EMAIL, refresh=None)
    state = _start_login(client)
    assert client.get(f"/api/auth/callback?code=the-code&state={state}", follow_redirects=False).status_code == 303
    db.expire_all()
    assert db.query(OAuthToken).one().refresh_token == "old-refresh"


def test_dev_login_404_outside_development(client) -> None:
    assert client.post("/api/auth/dev-login").status_code == 404


def test_dev_login_works_in_development(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "development")
    monkeypatch.setattr(get_settings(), "dev_login", True)
    assert client.post("/api/auth/dev-login").status_code == 200
    assert client.get("/api/auth/me").json()["email"] == TEST_EMAIL


def test_logout_kills_cookie(auth_client) -> None:
    assert auth_client.get("/api/auth/me").json()["signed_in"]
    raw = auth_client.cookies.get(COOKIE)
    auth_client.post("/api/auth/logout")
    auth_client.cookies.set(COOKIE, raw)
    assert auth_client.get("/api/auth/me").json()["signed_in"] is False


def test_disconnect_google_deletes_row(auth_client, db, monkeypatch) -> None:
    db.add(OAuthToken(provider="google", refresh_token="r", scopes=[]))
    db.commit()
    monkeypatch.setattr(auth_google, "revoke_token", lambda token: True)
    assert auth_client.post("/api/auth/disconnect-google").json() == {"ok": True, "revoked": True}
    assert db.query(OAuthToken).count() == 0


def _item(db, **kw: Any) -> Item:
    data: dict[str, Any] = {"kind": "deadline", "source_type": "fixture", "source_id": "d1", "title": "Case 4 brief"}
    data.update(kw)
    item = Item(**data)
    db.add(item)
    db.commit()
    return item


def test_items_dismiss_restore_and_dismissed_list(auth_client, db) -> None:
    item = _item(db, due_at=utcnow() - timedelta(hours=1),
                 payload={"fields": [{"label": "Course", "value": "FSA"}], "links": [{"bad": 1}]})
    _item(db, source_id="d2", title="Other", due_at=utcnow() + timedelta(days=2))
    rows = auth_client.get("/api/items").json()
    assert [r["title"] for r in rows] == ["Case 4 brief", "Other"]
    first = rows[0]
    assert first["overdue"] and first["fixture"] and first["meta"]
    assert first["dismiss_url"] == f"/api/items/{item.id}/dismiss"
    assert {"label": "Course", "value": "FSA"} in first["description"]["fields"]
    assert first["description"]["links"] == []  # malformed entry skipped

    assert auth_client.post(first["dismiss_url"]).status_code == 200
    assert [r["title"] for r in auth_client.get("/api/items").json()] == ["Other"]
    assert len(auth_client.get("/api/items?include_dismissed=true").json()) == 2
    dismissed = auth_client.get("/api/items/dismissed").json()
    assert [d["title"] for d in dismissed] == ["Case 4 brief"]
    assert dismissed[0]["restore_url"] == f"/api/items/{item.id}/restore"
    assert dismissed[0]["meta"].startswith("Deleted")

    assert auth_client.post(dismissed[0]["restore_url"]).status_code == 200
    assert len(auth_client.get("/api/items").json()) == 2
    assert auth_client.get("/api/items/dismissed").json() == []


def test_items_require_login(client) -> None:
    assert client.get("/api/items").status_code == 401


def test_dismiss_unknown_item_404(auth_client) -> None:
    assert auth_client.post("/api/items/00000000-0000-0000-0000-000000000000/dismiss").status_code == 404


def test_settings_status_shape(auth_client, db) -> None:
    from api.sources.base import ensure_source_rows, record_failure

    ensure_source_rows(db)
    record_failure(db, "laptop", TimeoutError())
    db.commit()
    body = auth_client.get("/api/settings/status").json()
    assert set(body) >= {"sources", "scheduler", "ai", "push"}
    by_id = {s["id"]: s for s in body["sources"]}
    assert len(by_id) == 7
    assert by_id["source_gmail"]["meta"] == "Off" and by_id["source_gmail"]["kind"] == "source"
    laptop = by_id["source_laptop"]
    assert laptop["meta"] == "Failing" and laptop["title"] == "Laptop folders"
    labels = {f["label"] for f in laptop["description"]["fields"]}
    assert {"Enabled", "Last sync", "Last error", "Failures in a row"} <= labels
    assert body["ai"]["provider"] == "fake" and body["ai"]["personal_data_allowed"] is False
    assert "key" not in " ".join(body["ai"].keys()).replace("keys_configured", "")
    assert body["push"] == {"vapid_public_key": None, "devices": 0, "device_labels": []}


def test_delete_all_requires_delete(auth_client) -> None:
    assert auth_client.post("/api/settings/delete-all", json={"confirm": "delete"}).status_code == 400
    assert auth_client.post("/api/settings/delete-all", json={}).status_code == 400


def test_delete_all_wipes_tables_and_old_cookie_dies(auth_client, db, monkeypatch) -> None:
    revoked: list[str] = []

    def fake_revoke(token: str) -> bool:
        revoked.append(token)
        return True

    monkeypatch.setattr(auth_google, "revoke_token", fake_revoke)
    _item(db)
    db.add(OAuthToken(provider="google", refresh_token="r-token", scopes=[]))
    db.add(PushSubscription(endpoint="https://push.example.test/1", keys={"p256dh": "a", "auth": "b"}))
    db.commit()
    old = auth_client.cookies.get(COOKIE)
    r = auth_client.post("/api/settings/delete-all", json={"confirm": "DELETE"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert revoked == ["r-token"]
    for table in ("items", "oauth_tokens", "push_subscriptions"):
        assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0  # noqa: S608
    assert db.execute(text("SELECT count(*) FROM alembic_version")).scalar() == 1
    auth_client.cookies.set(COOKIE, old)
    assert auth_client.get("/api/items").status_code == 401


def test_delete_all_keeps_epoch_increasing(db, monkeypatch) -> None:
    from api.delete_all import delete_all_data
    from api.deps import session_epoch
    from api.models import Setting

    monkeypatch.setattr(auth_google, "revoke_token", lambda token: True)
    db.add(Setting(key="session_epoch", value=3))
    db.commit()
    assert session_epoch(db) == 3  # row now loaded in the session
    assert delete_all_data(db) == {"tables": len(delete_all_tables(db)), "revoked": False}
    assert session_epoch(db) == 4


def delete_all_tables(db) -> list[str]:
    from api.delete_all import app_tables

    return app_tables(db)


def test_push_subscribe_and_test(auth_client, db, monkeypatch) -> None:
    import pywebpush

    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(pywebpush, "webpush", lambda **kw: sent.append(kw))
    monkeypatch.setattr(get_settings(), "vapid_public_key", "pub")
    monkeypatch.setattr(get_settings(), "vapid_private_key", "priv")
    sub = {"endpoint": "https://push.example.test/abc", "keys": {"p256dh": "p-key", "auth": "a-key"},
           "device_label": "Phone"}
    assert auth_client.post("/api/push/subscribe", json=sub).json()["devices"] == 1
    assert auth_client.post("/api/push/subscribe", json=sub).json()["devices"] == 1  # upsert
    raw_keys = db.execute(text("SELECT keys FROM push_subscriptions")).scalar()
    assert "p-key" not in raw_keys
    assert auth_client.get("/api/push/vapid-public-key").json() == {"vapid_public_key": "pub"}
    assert auth_client.post("/api/push/test").json() == {"devices": 1, "error": None}
    assert len(sent) == 1 and sent[0]["subscription_info"]["keys"]["auth"] == "a-key"
    assert auth_client.post("/api/push/unsubscribe", json={"endpoint": sub["endpoint"]}).json()["devices"] == 0


def test_push_test_without_vapid_reports_error(auth_client) -> None:
    body = auth_client.post("/api/push/test").json()
    assert body["devices"] == 0 and body["error"]


def test_fixture_answer_seed_is_verified_idempotent_and_stays_dismissed(db) -> None:
    from api.dev import fixtures_core
    from api.items_service import item_to_out

    assert fixtures_core.seed(db) == 1
    assert fixtures_core.seed(db) == 1
    db.commit()
    item = db.query(Item).filter_by(source_type="fixture", source_id=fixtures_core.ANSWER_ID).one()
    out = item_to_out(item)
    assert out.kind == "answer" and out.fixture and out.meta is None
    assert out.description.quotes[0].text == fixtures_core.QUOTE
    item.dismissed_at = utcnow()
    db.commit()
    fixtures_core.seed(db)
    db.commit()
    db.expire_all()
    assert db.query(Item).filter_by(source_id=fixtures_core.ANSWER_ID).one().dismissed_at is not None


def test_fixture_answer_skipped_when_quote_not_verbatim(db, monkeypatch) -> None:
    from api.dev import fixtures_core

    monkeypatch.setattr(fixtures_core, "QUOTE", "The write-up may be 2,000 words.")
    assert fixtures_core.seed(db) == 0
    assert db.query(Item).count() == 0


def test_dev_demo_path_end_to_end(client, db, fake_llm, monkeypatch) -> None:
    """Development start-up (every feature's hooks + fixtures), dev-login, then the core screens."""
    from api.startup import on_startup

    s = get_settings()
    monkeypatch.setattr(s, "app_env", "development")
    monkeypatch.setattr(s, "dev_login", True)
    monkeypatch.setattr(s, "fixtures", True)
    on_startup()
    assert client.post("/api/auth/dev-login").status_code == 200
    items = client.get("/api/items").json()
    assert any(i["kind"] == "answer" and i["fixture"] for i in items)
    assert all(i["title"] and "\n" not in i["title"] for i in items)
    status = client.get("/api/settings/status").json()
    assert len(status["sources"]) == 7
    first = items[0]
    assert client.post(first["dismiss_url"]).status_code == 200
    assert first["id"] in {d["id"] for d in client.get("/api/items/dismissed").json()}
    assert client.post(first["restore_url"]).status_code == 200
