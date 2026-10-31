"""Blind keyword index: lexemes are keyed hashes of tokens, never words.

Why: passage text is encrypted, so PostgreSQL cannot index it. Instead each passage gets a tsvector
(`passages.tsv`) whose lexemes are `h` + the first 10 hex chars of HMAC-SHA256(search_key, token).
The search key is derived (HKDF-SHA256, info `cos-search-v1`) from the FIRST key in
DATA_ENCRYPTION_KEY; it is never stored and never logged. Without that key the lexemes cannot be
turned back into words. See docs/SECURITY.md "Blind search index".

The tokens of a passage are those of its text + its document title + its AI description (so a title or
meaning match ranks every passage of that document), minus STOPWORDS. Tokeniser: api.find.bm25.tokenize.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
from collections.abc import Callable, Iterable
from functools import lru_cache
from typing import Any, cast

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import Table, bindparam, func, select, update
from sqlalchemy.orm import Session

from api.config import get_settings
from api.crypto import EncryptionKeyMissing
from api.db import try_advisory_xact_lock
from api.find.bm25 import STOPWORDS, tokenize
from api.models import Document, Passage, Setting

log = logging.getLogger("cos.find.blind")

INFO = b"cos-search-v1"
LEXEME_HEX = 10
MAX_TOKENS = 30_000  # keeps one tsvector far below PostgreSQL's 1 MB limit
KEY_ID_SETTING = "search_key_id"
PARTIAL_SETTING = "search_index_partial"
JOB_ID = "reindex_search"


class _Hasher:
    """Token -> lexeme, with a per-process cache (a vocabulary is small compared with the corpus)."""

    def __init__(self, key: bytes) -> None:
        self.key_id = hashlib.sha256(key).hexdigest()[:16]
        self._base = hmac.new(key, digestmod=hashlib.sha256)
        self._cache: dict[str, str] = {}

    def lexeme(self, token: str) -> str:
        out = self._cache.get(token)
        if out is None:
            h = self._base.copy()
            h.update(token.encode("utf-8"))
            out = "h" + h.hexdigest()[:LEXEME_HEX]
            if len(self._cache) < 1_000_000:
                self._cache[token] = out
        return out


def derive_search_key(fernet_keys: str) -> bytes:
    """HKDF-SHA256 of the first Fernet key (comma-separated list, first encrypts)."""
    keys = [k.strip() for k in fernet_keys.split(",") if k.strip()]
    if not keys:
        raise EncryptionKeyMissing("DATA_ENCRYPTION_KEY is not set. Run: python scripts/gen_secrets.py")
    raw = base64.urlsafe_b64decode(keys[0].encode())
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=INFO).derive(raw)


@lru_cache(maxsize=4)
def _hasher_for(fernet_keys: str) -> _Hasher:
    return _Hasher(derive_search_key(fernet_keys))


def hasher() -> _Hasher:
    return _hasher_for(get_settings().data_encryption_key)


def lexeme(token: str) -> str:
    return hasher().lexeme(token)


def index_lexemes(*parts: str | None) -> list[str]:
    """Ordered lexemes (repeats kept: positions give term frequency) for the non-stopword tokens."""
    h = hasher()
    toks = [t for part in parts if part for t in tokenize(part)]
    return [h.lexeme(t) for t in toks if t not in STOPWORDS][:MAX_TOKENS]


def passage_lexemes(passage_text: str, title: str, about: str | None) -> list[str]:
    return index_lexemes(passage_text, title, about)


_PASSAGES = cast(Table, Passage.__table__)
_UPDATE = (
    update(_PASSAGES)
    .where(_PASSAGES.c.id == bindparam("b_id"))
    .values(tsv=func.to_tsvector("simple", bindparam("b_doc")), ntokens=bindparam("b_n"))
)


def reindex_passages(db: Session, rows: Iterable[tuple[int, str, str, str | None]]) -> int:
    """rows = (passage_id, passage_text, document_title, ai_description). Writes tsv + ntokens."""
    params: list[dict[str, Any]] = []
    for pid, body, title, about in rows:
        lex = passage_lexemes(body, title, about)
        params.append({"b_id": pid, "b_doc": " ".join(lex), "b_n": len(lex)})
    if params:
        db.execute(_UPDATE, params)
    return len(params)


def refresh_document(db: Session, doc: Document) -> int:
    """Recompute the index of every passage of `doc` (title or AI description changed)."""
    db.flush()
    return reindex_passages(db, ((p.id, p.text, doc.title, doc.ai_description) for p in doc.passages))


# ---- key safety -----------------------------------------------------------------------------------

_verified_key_id: str | None = None


def _set_setting(db: Session, key: str, value: Any) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value
    db.flush()


def ensure_search_key(db: Session, *, force: bool = False) -> bool:
    """Make sure the stored index was built with the current key. If the key id differs (the first
    Fernet key was rotated), every tsv is cleared so the `reindex_search` job rebuilds them.
    Returns True when an index reset happened. Checked once per process unless `force`."""
    global _verified_key_id
    key_id = hasher().key_id
    if not force and _verified_key_id == key_id:
        return False
    row = db.get(Setting, KEY_ID_SETTING)
    reset = False
    if row is None:
        _set_setting(db, KEY_ID_SETTING, key_id)
    elif row.value != key_id:
        db.execute(update(_PASSAGES).values(tsv=None, ntokens=None))
        _set_setting(db, KEY_ID_SETTING, key_id)
        _set_setting(db, PARTIAL_SETTING, True)
        reset = True
        log.info("search key changed; blind index cleared for rebuild")
    _verified_key_id = key_id
    return reset


def forget_verified_key() -> None:
    """For tests."""
    global _verified_key_id
    _verified_key_id = None


def unindexed_count(db: Session) -> int:
    """Passages without a blind index yet (cheap: partial index on `tsv IS NULL`)."""
    return int(db.scalar(select(func.count()).select_from(Passage).where(Passage.tsv.is_(None))) or 0)


# ---- backfill job ---------------------------------------------------------------------------------


def reindex_pending(
    db: Session, *, budget_s: float | None = None, batch: int = 300,
    clock: Callable[[], float] = time.monotonic, commit: bool = True,
) -> dict[str, int]:
    """Fill `tsv` for passages that have none, oldest first, until the time budget is used.
    Sets/clears the `search_index_partial` flag the timer reads to run this job again at once."""
    budget = get_settings().sync_time_budget_s if budget_s is None else budget_s
    started = clock()
    ensure_search_key(db, force=True)
    done = 0
    while True:
        rows = db.execute(
            select(Passage.id, Passage.text, Document.title, Document.ai_description)
            .join(Document, Passage.document_id == Document.id)
            .where(Passage.tsv.is_(None))
            .order_by(Passage.id)
            .limit(batch)
        ).all()
        if not rows:
            break
        done += reindex_passages(db, rows)
        db.flush()
        if clock() - started >= budget:
            break
        if commit:
            # Commit per batch so progress survives a killed function; the xact lock is released by the
            # commit, so take it again (a second runner would only repeat idempotent work, but skip it).
            db.commit()
            from api.scheduler import lock_key

            if not try_advisory_xact_lock(db, lock_key(JOB_ID)):
                break
    remaining = unindexed_count(db)
    _set_setting(db, PARTIAL_SETTING, remaining > 0)
    log.info("search reindex done=%d remaining=%d", done, remaining)
    return {"indexed": done, "remaining": remaining}


def reset_index(db: Session) -> None:
    """Clear every blind index (all passages become 'unindexed'); the job rebuilds them."""
    db.execute(update(_PASSAGES).values(tsv=None, ntokens=None))
    _set_setting(db, PARTIAL_SETTING, True)
