"""Laptop helper tests: tmp_path folders, a fake extractor and httpx.MockTransport (no network)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from agent.client import ApiClient
from agent.config import AgentConfig, ConfigError, validate_api_url
from agent.queue import OfflineQueue
from agent.runner import REVOKED_MESSAGE, Agent
from agent.scanner import source_id_for
from api.parsing import ParsedPassage, ParseError

RAW_MARKER = "RAW-BYTES-MARKER"


def fake_extract(data: bytes, filename: str, mime: str | None) -> list[ParsedPassage]:
    if filename.startswith("broken"):
        raise ParseError("The PDF is damaged")
    text = data.decode("utf-8").replace(RAW_MARKER, "")
    return [ParsedPassage(location="lines 1-1", text=text, position=0)]


class FakeApi:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.raw: list[bytes] = []
        self.mode = "ok"  # ok | offline | 401
        self.auth: list[str | None] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.mode == "offline":
            raise httpx.ConnectError("down", request=request)
        self.auth.append(request.headers.get("authorization"))
        if self.mode == "401":
            return httpx.Response(401, json={"detail": "nope"})
        if request.url.path == "/api/agent/ping":
            return httpx.Response(200, json={"ok": True})
        self.raw.append(request.content)
        body = json.loads(request.content)
        self.calls.append(body)
        return httpx.Response(200, json={"upserted": len(body["documents"]), "deleted": len(body["deleted"]),
                                         "unreadable": len(body["unreadable"])})

    @property
    def docs(self) -> list[dict[str, Any]]:
        return [d for c in self.calls for d in c["documents"]]


@pytest.fixture
def env(tmp_path: Path) -> tuple[Agent, FakeApi, Path]:
    folder = tmp_path / "MESA"
    folder.mkdir()
    api = FakeApi()
    cfg = AgentConfig(folders=[str(folder)], api_url="http://localhost:8000", queue_max_items=3)
    client = ApiClient(cfg.api_url, "tok123", transport=httpx.MockTransport(api.handler))
    agent = Agent.create(cfg, client, agent_dir=tmp_path / "agentdir", extractor=fake_extract)
    return agent, api, folder


def write(path: Path, text: str, mtime: float | None = None) -> None:
    path.write_text(text, encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def test_full_scan_sends_passages_not_raw_bytes(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    write(folder / "notes.txt", f"WACC is 9%{RAW_MARKER}")
    (folder / "sub").mkdir()
    write(folder / "sub" / "deck.md", "Porter five forces")
    write(folder / "~$notes.docx", "lockfile")
    write(folder / "scratch.tmp", "temp")
    write(folder / "photo.jpg", "not supported")
    agent.scan_and_queue()
    assert agent.flush(force=True)
    titles = sorted(d["title"] for d in api.docs)
    assert titles == ["deck.md", "notes.txt"]
    doc = next(d for d in api.docs if d["title"] == "notes.txt")
    assert doc["source_id"] == source_id_for(folder / "notes.txt")
    assert doc["passages"] == [{"location": "lines 1-1", "text": "WACC is 9%", "position": 0}]
    assert doc["path"].endswith("notes.txt") and doc["modified_at"].endswith("+00:00")
    assert all(RAW_MARKER.encode() not in raw for raw in api.raw)
    assert api.auth[0] == "Bearer tok123"
    assert len(agent.queue) == 0 and agent.state.last_success


def test_unchanged_not_resent_modified_resent_deleted_reported(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    write(folder / "a.txt", "alpha", mtime=1_700_000_000)
    write(folder / "b.txt", "beta", mtime=1_700_000_000)
    agent.scan_and_queue()
    agent.flush(force=True)
    assert len(api.calls) == 1

    agent.scan_and_queue()  # nothing changed
    agent.flush(force=True)
    assert len(api.calls) == 1

    os.utime(folder / "b.txt", (1_700_000_500, 1_700_000_500))  # touched, same content
    agent.scan_and_queue()
    agent.flush(force=True)
    assert len(api.calls) == 1

    write(folder / "a.txt", "alpha v2", mtime=1_700_001_000)
    (folder / "b.txt").unlink()
    agent.scan_and_queue()
    agent.flush(force=True)
    last = api.calls[-1]
    assert [d["title"] for d in last["documents"]] == ["a.txt"]
    assert last["documents"][0]["passages"][0]["text"] == "alpha v2"
    assert last["deleted"] == [source_id_for(folder / "b.txt")]


def test_parse_failure_reports_name_only(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    write(folder / "broken.txt", "SECRET CONTENT")
    agent.scan_and_queue()
    agent.flush(force=True)
    assert api.calls[-1]["unreadable"] == [{"name": "broken.txt", "reason": "The PDF is damaged"}]
    assert api.calls[-1]["documents"] == []
    assert all(b"SECRET CONTENT" not in raw for raw in api.raw)


def test_size_cap_skips_large_files(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    agent.config.max_file_mb = 0.0001  # ~100 bytes
    write(folder / "big.txt", "x" * 500)
    agent.scan_and_queue()
    agent.flush(force=True)
    assert api.docs == []
    assert api.calls[-1]["unreadable"][0]["name"] == "big.txt"


def test_offline_queues_then_flushes_on_recovery(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    api.mode = "offline"
    write(folder / "a.txt", "alpha")
    agent.scan_and_queue()
    assert not agent.flush(force=True)
    assert len(agent.queue) == 1 and agent.state.last_error and agent.backoff.attempts == 1
    assert not agent.flush()  # still inside the backoff window: no attempt
    api.mode = "ok"
    assert agent.flush(force=True)
    assert len(agent.queue) == 0 and [d["title"] for d in api.docs] == ["a.txt"]
    assert agent.backoff.attempts == 0


def test_backoff_is_capped_at_15_minutes(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, _, _ = env
    delays = [agent.backoff.next_delay() for _ in range(30)]
    assert max(delays) <= 15 * 60 and delays[0] <= 4


def test_queue_bound_drops_oldest(tmp_path: Path) -> None:
    q = OfflineQueue(tmp_path / "q", max_items=2)
    for i in range(4):
        q.put({"documents": [{"source_id": f"s{i}", "passages": []}], "deleted": [], "unreadable": []})
    assert len(q) == 2 and q.dropped == 2
    assert q.dropped_source_ids == ["s0", "s1"]
    first = q.peek()
    assert first and first[1]["documents"][0]["source_id"] == "s2"

    small = OfflineQueue(tmp_path / "q2", max_items=100, max_bytes=200)
    for i in range(5):
        small.put({"documents": [], "deleted": [f"{i}" * 60], "unreadable": []})
    assert small.size_bytes() <= 200 or len(small) == 1


def test_dropped_payload_files_are_resent_later(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    agent.queue.max_items = 1
    api.mode = "offline"
    write(folder / "a.txt", "alpha", mtime=1_700_000_000)
    agent.scan_and_queue()
    write(folder / "b.txt", "beta", mtime=1_700_000_000)
    agent.scan_and_queue()  # drops the payload holding a.txt and forgets it
    api.mode = "ok"
    agent.flush(force=True)
    agent.scan_and_queue()
    agent.flush(force=True)
    assert sorted(d["title"] for d in api.docs) == ["a.txt", "b.txt"]


def test_http_non_localhost_refused() -> None:
    with pytest.raises(ConfigError):
        validate_api_url("http://cos.example.com")
    with pytest.raises(ConfigError):
        ApiClient("http://10.0.0.5:8000", "t")
    assert validate_api_url("https://cos.example.com/") == "https://cos.example.com"
    assert validate_api_url("http://127.0.0.1:8000") == "http://127.0.0.1:8000"


def test_401_stops_sending(env: tuple[Agent, FakeApi, Path], capsys: pytest.CaptureFixture[str]) -> None:
    agent, api, folder = env
    api.mode = "401"
    write(folder / "a.txt", "alpha")
    agent.scan_and_queue()
    assert not agent.flush(force=True)
    assert agent.revoked and REVOKED_MESSAGE in capsys.readouterr().out
    attempts = len(api.auth)
    api.mode = "ok"
    assert not agent.flush(force=True)
    assert len(api.auth) == attempts and len(agent.queue) == 1


def test_batches_bounded_by_passage_count(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env

    def many(data: bytes, filename: str, mime: str | None) -> list[ParsedPassage]:
        return [ParsedPassage(location=f"p. {i}", text="t", position=i) for i in range(200)]

    agent.extractor = many
    agent.queue.max_items = 50
    for i in range(4):
        write(folder / f"f{i}.txt", str(i))
    assert agent.scan_and_queue() == 2  # 4 x 200 passages -> 400 + 400
    agent.flush(force=True)
    assert all(sum(len(d["passages"]) for d in c["documents"]) <= 500 for c in api.calls)
    assert len(api.docs) == 4


def test_removed_folder_entries_deleted_but_missing_folder_kept(env: tuple[Agent, FakeApi, Path]) -> None:
    agent, api, folder = env
    write(folder / "a.txt", "alpha")
    agent.scan_and_queue()
    agent.flush(force=True)
    renamed = folder.with_name("MESA-offline")
    folder.rename(renamed)  # folder unavailable (e.g. unplugged drive): no mass delete
    agent.scan_and_queue()
    agent.flush(force=True)
    assert len(api.calls) == 1
    agent.config.folders = []  # folder removed from config: its files are hidden in the app
    agent.scan_and_queue()
    agent.flush(force=True)
    assert api.calls[-1]["deleted"] == [source_id_for(folder / "a.txt")]


def test_real_extractor_on_text_file(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    write(folder / "case.txt", "Line one about WACC.\nLine two about beta.\n")
    api = FakeApi()
    cfg = AgentConfig(folders=[str(folder)], api_url="http://localhost:8000")
    client = ApiClient(cfg.api_url, "t", transport=httpx.MockTransport(api.handler))
    agent = Agent.create(cfg, client, agent_dir=tmp_path / "agentdir")  # default: api.parsing.extract_passages
    agent.scan_and_queue()
    assert agent.flush(force=True)
    passages = api.docs[0]["passages"]
    assert passages and "WACC" in passages[0]["text"] and passages[0]["location"]
