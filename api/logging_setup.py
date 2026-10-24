"""Logging that never carries personal content.

Rule for every module: log ids, counts, durations, status codes and exception TYPES only — never
email bodies, document text, titles, queries, tokens or passwords. The filter below is a second line
of defence: it redacts anything that looks like a bearer token, Fernet token or API key.
"""

from __future__ import annotations

import logging
import re

_SECRETISH = re.compile(
    r"(gAAAAA[0-9A-Za-z_\-=]{20,}|AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}|ya29\.[0-9A-Za-z_\-.]+"
    r"|(?i:bearer)\s+[0-9A-Za-z_\-.=]+)"
)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if _SECRETISH.search(msg):
            record.msg = _SECRETISH.sub("[REDACTED]", msg)
            record.args = ()
        return True


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if getattr(root, "_cos_configured", False):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.addFilter(RedactFilter())
    root.addHandler(handler)
    root.setLevel(level)
    for noisy in ("httpx", "httpcore", "google_genai", "googleapiclient", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    root._cos_configured = True  # type: ignore[attr-defined]
