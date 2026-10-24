"""The helper's main loop: scan -> queue -> flush, with watchdog observers (debounced) for quick
pick-up of changes and a full rescan every `rescan_minutes`. Uploads retry with exponential backoff
and jitter capped at 15 minutes. A 401 stops all sending: the token was revoked in the app.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent.client import ApiClient, Rejected, RetryLater, TokenRevoked
from agent.config import AGENT_DIR, AgentConfig
from agent.queue import OfflineQueue
from agent.scanner import Extractor, scan
from agent.state import State

log = logging.getLogger("cos.agent")
REVOKED_MESSAGE = "Device token revoked or invalid"


@dataclass
class Backoff:
    base: float = 2.0
    cap: float = 15 * 60.0
    attempts: int = 0

    def next_delay(self) -> float:
        self.attempts += 1
        ceiling = min(self.cap, self.base * (2 ** min(self.attempts, 20)))
        return random.uniform(ceiling / 2, ceiling)  # jitter so retries don't line up

    def reset(self) -> None:
        self.attempts = 0


@dataclass
class Agent:
    config: AgentConfig
    client: ApiClient
    state: State
    queue: OfflineQueue
    extractor: Extractor | None = None
    backoff: Backoff = field(default_factory=Backoff)
    next_attempt: float = 0.0
    revoked: bool = False

    @classmethod
    def create(cls, config: AgentConfig, client: ApiClient, agent_dir: Path = AGENT_DIR,
               extractor: Extractor | None = None) -> Agent:
        return cls(config=config, client=client, state=State.load(agent_dir / "state" / "state.json"),
                   queue=OfflineQueue(agent_dir / "queue", max_items=config.queue_max_items,
                                      max_bytes=config.queue_max_bytes),
                   extractor=extractor)

    def scan_and_queue(self) -> int:
        """Scan the folders and queue every changed payload; returns the number of payloads queued."""
        result = scan(self.config.folders, self.state, max_file_bytes=self.config.max_file_bytes,
                      extractor=self.extractor)
        batches = result.batches()
        for payload in batches:
            self.queue.put(payload)
        result.apply_to(self.state)
        # Payloads dropped from a full queue: forget those files so the next scan sends them again.
        for sid in self.queue.dropped_source_ids:
            self.state.files.pop(sid, None)
        self.queue.dropped_source_ids.clear()
        self.state.save()
        return len(batches)

    def flush(self, *, force: bool = False) -> bool:
        """Send queued payloads oldest-first. Returns True when the queue is empty afterwards."""
        if self.revoked:
            return False
        if not force and time.monotonic() < self.next_attempt:
            return False
        while (item := self.queue.peek()) is not None:
            path, payload = item
            try:
                stats = self.client.ingest(payload)
            except TokenRevoked:
                self.revoked = True
                self._record_error(REVOKED_MESSAGE)
                print(REVOKED_MESSAGE)
                return False
            except RetryLater as exc:
                delay = self.backoff.next_delay()
                self.next_attempt = time.monotonic() + delay
                self._record_error(f"API not reachable ({exc}); retrying in {int(delay)}s")
                log.warning("upload failed (%s); retry in %ds, queued=%d", exc, int(delay), len(self.queue))
                return False
            except Rejected as exc:
                log.warning("API rejected an upload (%s); dropping it", exc)
                self._forget(payload)
                self.queue.remove(path)
                continue
            self.queue.remove(path)
            self.backoff.reset()
            self.next_attempt = 0.0
            self.state.last_success = datetime.now(UTC).isoformat()
            self.state.last_error = None
            self.state.save()
            log.info("uploaded docs=%s deleted=%s unreadable=%s", stats.get("upserted"), stats.get("deleted"),
                     stats.get("unreadable"))
        return True

    def _forget(self, payload: dict[str, Any]) -> None:
        for doc in payload.get("documents", []):
            self.state.files.pop(doc.get("source_id"), None)
        self.state.save()

    def _record_error(self, msg: str) -> None:
        self.state.last_error = msg
        self.state.save()

    def status(self) -> dict[str, Any]:
        return {"queued": len(self.queue), "queued_bytes": self.queue.size_bytes(),
                "last_success": self.state.last_success, "last_error": self.state.last_error,
                "tracked_files": len(self.state.files), "folders": list(self.config.folders)}

    def run_forever(self, stop: threading.Event | None = None) -> None:
        """First run: full scan. Then debounced watchdog events plus a periodic full rescan."""
        from watchdog.events import FileSystemEvent, FileSystemEventHandler
        from watchdog.observers import Observer

        stop = stop or threading.Event()
        changed = threading.Event()
        last_event = [0.0]

        class _Handler(FileSystemEventHandler):
            def on_any_event(self, event: FileSystemEvent) -> None:
                last_event[0] = time.monotonic()
                changed.set()

        observer = Observer()
        for folder in self.config.folders:
            if Path(folder).is_dir():
                observer.schedule(_Handler(), folder, recursive=True)
        observer.start()
        try:
            self.scan_and_queue()
            self.flush(force=True)
            last_full = time.monotonic()
            while not stop.is_set() and not self.revoked:
                stop.wait(1.0)
                now = time.monotonic()
                due_full = now - last_full >= self.config.rescan_minutes * 60
                due_watch = changed.is_set() and now - last_event[0] >= self.config.debounce_seconds
                if due_full or due_watch:
                    changed.clear()
                    self.scan_and_queue()
                    if due_full:
                        last_full = now
                    self.flush(force=True)  # fresh changes: try right away
                elif len(self.queue):
                    self.flush()
        finally:
            observer.stop()
            observer.join(timeout=5)
