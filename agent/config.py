"""Helper configuration. The helper reads ONLY the folders listed in agent/config.json, and talks to
the API only over HTTPS (plain http:// is allowed for localhost during development). The device token
comes from the COS_DEVICE_TOKEN env var or the gitignored agent/device_token file, never config.json.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

AGENT_DIR = Path(__file__).resolve().parent
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigError(ValueError):
    pass


@dataclass
class AgentConfig:
    folders: list[str] = field(default_factory=list)
    api_url: str = "http://localhost:8000"
    label: str = "My laptop"
    max_file_mb: float = 50
    queue_max_items: int = 200
    queue_max_mb: float = 50
    rescan_minutes: float = 30
    debounce_seconds: float = 5

    @property
    def max_file_bytes(self) -> int:
        return int(self.max_file_mb * 1024 * 1024)

    @property
    def queue_max_bytes(self) -> int:
        return int(self.queue_max_mb * 1024 * 1024)


def validate_api_url(url: str) -> str:
    """Return the URL without a trailing slash; refuse anything but https (or http to localhost)."""
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if not host:
        raise ConfigError("api_url must be a full URL, for example https://your-app.example")
    if parsed.scheme == "https":
        return url.strip().rstrip("/")
    if parsed.scheme == "http" and host in LOCAL_HOSTS:
        return url.strip().rstrip("/")
    raise ConfigError("api_url must use https:// (plain http:// is only allowed for localhost)")


def load_config(path: Path | None = None) -> AgentConfig:
    path = path or AGENT_DIR / "config.json"
    if not path.exists():
        raise ConfigError(f"{path} not found. Copy agent/config.example.json to agent/config.json first.")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name} is not valid JSON (line {exc.lineno})") from None
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name} must be a JSON object")
    known = set(AgentConfig.__dataclass_fields__)
    cfg = AgentConfig(**{k: v for k, v in raw.items() if k in known})
    if not isinstance(cfg.folders, list) or not all(isinstance(f, str) for f in cfg.folders):
        raise ConfigError("folders must be a list of folder paths")
    cfg.folders = [str(Path(f).expanduser().resolve()) for f in cfg.folders]
    cfg.api_url = validate_api_url(cfg.api_url)
    return cfg


def load_token(agent_dir: Path = AGENT_DIR) -> str | None:
    token = os.environ.get("COS_DEVICE_TOKEN", "").strip()
    if token:
        return token
    token_file = agent_dir / "device_token"
    if token_file.exists():
        return token_file.read_text(encoding="utf-8").strip() or None
    return None
