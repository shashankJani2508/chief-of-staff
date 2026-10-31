"""App-level encryption for every sensitive field (CLAUDE.md "Data safety model").

The key lives only in the server environment (DATA_ENCRYPTION_KEY), never in the database or git.
DATA_ENCRYPTION_KEY may hold several comma-separated Fernet keys: the first encrypts, all decrypt,
so keys can be rotated without losing data. Losing every key makes encrypted data unrecoverable.

Generate keys (plus the other local secrets):  .venv\\Scripts\\python scripts\\gen_secrets.py
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from api.config import get_settings


class EncryptionKeyMissing(RuntimeError):
    pass


@lru_cache
def _fernet() -> MultiFernet:
    raw = get_settings().data_encryption_key
    keys = [k.strip() for k in raw.split(",") if k.strip()]
    if not keys:
        raise EncryptionKeyMissing(
            "DATA_ENCRYPTION_KEY is not set. Run: python scripts/gen_secrets.py"
        )
    return MultiFernet([Fernet(k.encode()) for k in keys])


def reset_key_cache() -> None:
    """For tests that swap keys."""
    _fernet.cache_clear()


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:  # never include the token or plaintext in the message
        raise ValueError("Could not decrypt a stored value (wrong DATA_ENCRYPTION_KEY?)") from exc


def encrypt_json(value: Any) -> str:
    return encrypt(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str))


def decrypt_json(token: str) -> Any:
    return json.loads(decrypt(token))


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    try:
        return _fernet().decrypt(token)
    except InvalidToken:
        raise ValueError("stored data could not be decrypted (wrong DATA_ENCRYPTION_KEY?)") from None
