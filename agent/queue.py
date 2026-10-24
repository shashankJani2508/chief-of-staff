"""Bounded offline queue (agent/queue/*.json). Every upload goes through it, so nothing is lost while
the laptop is offline or the API is down. When the queue is full (max items or max MB) the OLDEST
payload is dropped with a warning and its documents' source_ids are handed back to the runner, which
forgets them in the state file so the next scan sends them again (deletions in a dropped payload are
lost; the server keeps those files until they are deleted in the app). Payloads hold extracted text
and stay on this laptop, next to the original files.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("cos.agent.queue")


class OfflineQueue:
    def __init__(self, directory: Path, *, max_items: int = 200, max_bytes: int = 50 * 1024 * 1024) -> None:
        self.dir = directory
        self.max_items = max(1, max_items)
        self.max_bytes = max(1, max_bytes)
        self.dropped = 0
        self.dropped_source_ids: list[str] = []
        self.dir.mkdir(parents=True, exist_ok=True)

    def _files(self) -> list[Path]:
        return sorted(self.dir.glob("*.json"))  # names start with a zero-padded ns timestamp => FIFO

    def __len__(self) -> int:
        return len(self._files())

    def size_bytes(self) -> int:
        return sum(f.stat().st_size for f in self._files())

    def put(self, payload: dict[str, Any]) -> Path:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        fd, tmp = tempfile.mkstemp(dir=self.dir, suffix=".part")
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        # Windows clocks can return the same time_ns for back-to-back calls, so never reuse or go
        # below the newest name already queued (keeps FIFO order strict).
        stamp = time.time_ns()
        existing = self._files()
        if existing:
            try:
                stamp = max(stamp, int(existing[-1].name.split("-", 1)[0]) + 1)
            except ValueError:
                pass
        path = self.dir / f"{stamp:020d}-{os.getpid()}-{Path(tmp).stem[-6:]}.json"
        os.replace(tmp, path)
        self._enforce_bounds(keep=path)
        return path

    def _enforce_bounds(self, keep: Path) -> None:
        files = self._files()
        total = sum(f.stat().st_size for f in files)
        while files and (len(files) > self.max_items or total > self.max_bytes):
            oldest = files[0]
            if oldest == keep and len(files) == 1:
                break  # a single payload larger than the cap is still kept, so it is not lost silently
            if oldest == keep:
                oldest = files[1]
            total -= oldest.stat().st_size
            try:
                payload = json.loads(oldest.read_text(encoding="utf-8"))
                self.dropped_source_ids.extend(d["source_id"] for d in payload.get("documents", []))
            except (OSError, ValueError, KeyError, TypeError):
                pass
            oldest.unlink(missing_ok=True)
            files.remove(oldest)
            self.dropped += 1
            log.warning("offline queue full; dropped the oldest upload (dropped=%d)", self.dropped)

    def peek(self) -> tuple[Path, dict[str, Any]] | None:
        for f in self._files():
            try:
                return f, json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                log.warning("skipping an unreadable queue file")
                f.unlink(missing_ok=True)
        return None

    def remove(self, path: Path) -> None:
        path.unlink(missing_ok=True)
