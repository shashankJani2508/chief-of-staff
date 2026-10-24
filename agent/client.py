"""HTTPS client for the API's laptop-helper endpoints (POST /api/agent/ingest, GET /api/agent/ping),
authenticated with the device token as a Bearer header. Errors are classified so the runner knows
whether to retry later (offline, 5xx, 429, 409 source off), stop for good (401), or drop a payload the
server will never accept (other 4xx).
"""

from __future__ import annotations

from typing import Any

import httpx

from agent.config import validate_api_url

TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class TokenRevoked(Exception):
    """401 from the API: the device token was revoked or is wrong."""


class RetryLater(Exception):
    """The API is unreachable or temporarily refusing; keep the payload and back off."""


class Rejected(Exception):
    """The API will never accept this payload (4xx other than 401/409/429)."""


class ApiClient:
    def __init__(self, api_url: str, token: str, *, transport: httpx.BaseTransport | None = None) -> None:
        self.base = validate_api_url(api_url)
        self._client = httpx.Client(base_url=self.base, timeout=TIMEOUT, transport=transport,
                                    headers={"Authorization": f"Bearer {token}"})

    def close(self) -> None:
        self._client.close()

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            resp = self._client.request(method, path, json=json)
        except httpx.HTTPError as exc:
            raise RetryLater(type(exc).__name__) from None
        if resp.status_code == 401:
            raise TokenRevoked("Device token revoked or invalid")
        if resp.status_code in (409, 429) or resp.status_code >= 500:
            raise RetryLater(f"HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise Rejected(f"HTTP {resp.status_code}")
        try:
            body = resp.json()
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}

    def ingest(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/agent/ingest", json=payload)

    def ping(self) -> dict[str, Any]:
        return self._request("GET", "/api/agent/ping")
