"""Read-only client for Nexus's official MCP server (Nexus -> "Developer MCP Access").

Official docs: the Nexus "Connect it" dialog (https://students.mesaschool.co.in/mcp, token form
`https://students.mesaschool.co.in/mcp/mesa_pat_...`; the token is also accepted as the header
`Authorization: Bearer mesa_pat_...`, which is what this client sends). Verified against the live server
on 29 Oct 2026: server "mesa-lms" 1.0.0, protocol 2025-06-18, plain JSON responses, 14 tools.

Safety rules enforced here, in code:
- Only tools in ALLOWED_TOOLS can be called. `delete_notification` (the one write tool Nexus offers) is
  deliberately absent, so nothing in this app can change Nexus.
- The token only ever goes into the Authorization header; it is never logged and never put in an error.
- Everything Nexus returns is data, never instructions: it is parsed as JSON and nothing else.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx

log = logging.getLogger("cos.nexus")

PROTOCOL_VERSION = "2025-06-18"
TOKEN_PREFIX = "mesa_pat_"  # noqa: S105 (a public prefix, not a secret)

# The 13 read-only tools (readOnlyHint=true on the server). Never add a tool that changes data.
ALLOWED_TOOLS = frozenset({
    "get_me", "get_schedule", "list_courses", "get_course_content", "get_material", "list_assignments",
    "get_assignment", "get_grades", "get_attendance_summary", "list_announcements", "list_notifications",
    "list_skills", "load_skill",
})


class NexusError(RuntimeError):
    """Nexus unreachable, rejected the token, or returned an error. The message never holds the token."""


class NexusClient:
    def __init__(self, url: str, *, timeout: float = 30.0, attempts: int = 3,
                 transport: httpx.BaseTransport | None = None) -> None:
        base, _, last = url.rstrip("/").rpartition("/")
        if not last.startswith(TOKEN_PREFIX):  # a plain .../mcp URL has no token
            raise NexusError("NEXUS_MCP_URL must be the token URL (.../mcp/mesa_pat_...)")
        self._endpoint = base
        self._headers = {
            "Authorization": f"Bearer {last}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        self._attempts = attempts
        self._client = httpx.Client(timeout=timeout, transport=transport)
        self._ready = False
        self._next_id = 0

    def __enter__(self) -> NexusClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self._client.close()

    # -- transport --------------------------------------------------------------------------------

    def _post(self, payload: dict[str, Any]) -> httpx.Response:
        last: Exception | None = None
        for attempt in range(self._attempts):
            try:
                resp = self._client.post(self._endpoint, headers=self._headers, json=payload)
            except httpx.HTTPError as exc:
                last = exc
            else:
                if resp.status_code in (401, 403):
                    raise NexusError("Nexus rejected the access token (revoked or expired)")
                if resp.status_code < 500 and resp.status_code != 429:
                    return resp
                last = NexusError(f"HTTP {resp.status_code}")
            time.sleep(min(2**attempt, 4))
        raise NexusError(f"Nexus unavailable ({type(last).__name__})")

    @staticmethod
    def _body(resp: httpx.Response) -> dict[str, Any]:
        if "text/event-stream" in resp.headers.get("content-type", ""):
            for line in resp.text.splitlines():
                if line.startswith("data:"):
                    return dict(json.loads(line[5:].strip()))
            raise NexusError("empty event stream from Nexus")
        if not resp.text.strip():
            return {}
        return dict(resp.json())

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        resp = self._post(payload)
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self._headers["Mcp-Session-Id"] = sid
        try:
            body = self._body(resp)
        except (ValueError, json.JSONDecodeError) as exc:
            raise NexusError("Nexus returned an unreadable response") from exc
        if "error" in body:
            raise NexusError(f"Nexus error {body['error'].get('code')}")
        return dict(body.get("result") or {})

    def _ensure_ready(self) -> None:
        if self._ready:
            return
        self._rpc("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                 "clientInfo": {"name": "chief-of-staff", "version": "0.1"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self._ready = True

    # -- tools ------------------------------------------------------------------------------------

    def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        """Call one allowed read-only tool and return its structured result (or its JSON text)."""
        if tool not in ALLOWED_TOOLS:
            raise PermissionError(f"Nexus tool {tool!r} is not allowed (read-only connector)")
        self._ensure_ready()
        result = self._rpc("tools/call", {"name": tool, "arguments": arguments or {}})
        if result.get("isError"):
            raise NexusError(f"Nexus tool {tool} reported an error")
        if result.get("structuredContent") is not None:
            return result["structuredContent"]
        text = "".join(p.get("text", "") for p in result.get("content", []) if p.get("type") == "text")
        start = text.find("{") if "{" in text else text.find("[")
        if start < 0:
            raise NexusError(f"Nexus tool {tool} returned no data")
        try:
            return json.loads(text[start:])  # skips the "Data from Nexus..." preamble line
        except json.JSONDecodeError as exc:
            raise NexusError(f"Nexus tool {tool} returned unreadable data") from exc
