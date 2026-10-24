"""Folder scanner: walks only the configured folders, extracts text locally with the shared
api.parsing.extract_passages, and returns upload payloads plus the state changes to apply once those
payloads are safely queued. Raw file bytes never leave this module; parse failures report the file
NAME and a short reason only.
"""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import os
import stat
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent.state import State

log = logging.getLogger("cos.agent.scanner")

Extractor = Callable[[bytes, str, str | None], list[Any]]
MAX_PASSAGES_PER_REQUEST = 500  # mirrors the API setting agent_max_passages_per_request


def source_id_for(path: str | Path) -> str:
    normalised = os.path.normcase(os.path.abspath(str(path)))
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def _supported_extensions() -> tuple[str, ...]:
    from api.parsing import SUPPORTED_EXTENSIONS

    return SUPPORTED_EXTENSIONS


def _default_extractor(data: bytes, filename: str, mime: str | None) -> list[Any]:
    from api.parsing import extract_passages

    return extract_passages(data, filename, mime)


def is_skipped_name(name: str) -> bool:
    low = name.lower()
    return low.startswith(("~$", ".~lock", ".")) or low.endswith((".tmp", "~"))


def _is_hidden(st: os.stat_result) -> bool:
    attrs = getattr(st, "st_file_attributes", 0)  # Windows only
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0))


def iter_candidates(folder: Path, exts: tuple[str, ...]) -> Iterator[tuple[Path, os.stat_result]]:
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not is_skipped_name(d)]
        for name in filenames:
            if is_skipped_name(name) or not name.lower().endswith(exts):
                continue
            p = Path(dirpath) / name
            try:
                st = p.stat()
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and not _is_hidden(st):
                yield p, st


@dataclass
class ScanResult:
    documents: list[dict[str, Any]] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    unreadable: list[dict[str, str]] = field(default_factory=list)
    state_updates: dict[str, dict[str, Any]] = field(default_factory=dict)
    state_removals: list[str] = field(default_factory=list)
    seen: int = 0

    @property
    def has_changes(self) -> bool:
        return bool(self.documents or self.deleted or self.unreadable)

    def apply_to(self, state: State) -> None:
        for sid in self.state_removals:
            state.files.pop(sid, None)
        state.files.update(self.state_updates)

    def batches(self, max_passages: int = MAX_PASSAGES_PER_REQUEST) -> list[dict[str, Any]]:
        """Split into request payloads bounded by passage count (deletions/unreadable ride on the first)."""
        out: list[dict[str, Any]] = []
        current: list[dict[str, Any]] = []
        count = 0
        for doc in self.documents:
            n = len(doc["passages"])
            if current and count + n > max_passages:
                out.append({"documents": current, "deleted": [], "unreadable": []})
                current, count = [], 0
            current.append(doc)
            count += n
        if current or not out:
            out.append({"documents": current, "deleted": [], "unreadable": []})
        out[0]["deleted"] = list(self.deleted)
        out[0]["unreadable"] = list(self.unreadable)
        return [b for b in out if b["documents"] or b["deleted"] or b["unreadable"]]


def _short_reason(exc: Exception) -> str:
    # Our parsing errors never carry file content; anything else is reduced to its type name.
    from api.parsing import ParseError, UnsupportedFile

    if isinstance(exc, ParseError | UnsupportedFile):
        return (str(exc) or type(exc).__name__)[:200]
    return f"Could not read the file ({type(exc).__name__})"


def scan(folders: list[str], state: State, *, max_file_bytes: int,
         extractor: Extractor | None = None) -> ScanResult:
    extractor = extractor or _default_extractor
    exts = _supported_extensions()
    result = ScanResult()
    seen_ids: set[str] = set()
    available_roots: set[str] = set()
    for folder in folders:
        root = Path(folder)
        if not root.is_dir():
            log.warning("a configured folder is not available; skipping it this scan")
            continue
        available_roots.add(str(root))
        for path, st in iter_candidates(root, exts):
            sid = source_id_for(path)
            seen_ids.add(sid)
            result.seen += 1
            prev = state.files.get(sid)
            if prev and prev.get("size") == st.st_size and prev.get("mtime") == st.st_mtime:
                continue  # unchanged on disk: not even read
            entry: dict[str, Any] = {"path": str(path), "root": str(root), "size": st.st_size,
                                     "mtime": st.st_mtime}
            if st.st_size > max_file_bytes:
                result.unreadable.append({"name": path.name, "reason": "Larger than the size limit"})
                result.state_updates[sid] = {**entry, "hash": None, "unreadable": True}
                continue
            try:
                data = path.read_bytes()
            except OSError as exc:
                result.unreadable.append({"name": path.name, "reason": _short_reason(exc)})
                continue  # no state update: retried on the next scan
            content_hash = hashlib.sha256(data).hexdigest()
            entry["hash"] = content_hash
            if prev and prev.get("hash") == content_hash:
                result.state_updates[sid] = {**prev, **entry}  # touched but identical: refresh mtime only
                continue
            mime = mimetypes.guess_type(path.name)[0]
            try:
                passages = extractor(data, path.name, mime)
            except Exception as exc:  # noqa: BLE001 - any parser failure becomes a name-only report
                result.unreadable.append({"name": path.name, "reason": _short_reason(exc)})
                result.state_updates[sid] = {**entry, "unreadable": True}
                continue
            finally:
                del data
            if len(passages) > MAX_PASSAGES_PER_REQUEST:
                result.unreadable.append({"name": path.name, "reason": "Too long to index in one piece"})
                result.state_updates[sid] = {**entry, "unreadable": True}
                continue
            result.documents.append({
                "source_id": sid,
                "title": path.name,
                "path": str(path),
                "mime": mime,
                "modified_at": datetime.fromtimestamp(st.st_mtime, tz=UTC).isoformat(),
                "content_hash": content_hash,
                "passages": [{"location": p.location, "text": p.text, "position": p.position} for p in passages],
            })
            result.state_updates[sid] = entry
    configured = {str(Path(f)) for f in folders}
    for sid, entry in state.files.items():
        if sid in seen_ids:
            continue
        entry_root = entry.get("root")
        if entry_root in available_roots or entry_root not in configured:
            # Gone from an available folder, or its folder was removed from config: hide it in the app.
            # A folder that is merely unavailable (unplugged drive) does not count as a deletion.
            result.deleted.append(sid)
            result.state_removals.append(sid)
    log.info("scan done files=%d changed=%d deleted=%d unreadable=%d", result.seen, len(result.documents),
             len(result.deleted), len(result.unreadable))
    return result
