"""Local scan state (agent/state/state.json): source_id -> path, folder, size, mtime and content hash,
so unchanged files are never re-read or re-sent and deletions can be detected. Holds no file text.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class State:
    path: Path
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    last_success: str | None = None  # UTC ISO time of the last accepted upload
    last_error: str | None = None  # short, content-free reason

    @classmethod
    def load(cls, path: Path) -> State:
        if not path.exists():
            return cls(path=path)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls(path=path)  # a corrupt state only costs one full re-send
        return cls(path=path, files=dict(raw.get("files", {})), last_success=raw.get("last_success"),
                   last_error=raw.get("last_error"))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"files": self.files, "last_success": self.last_success, "last_error": self.last_error}
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, self.path)  # atomic, so a crash never leaves half a state file
