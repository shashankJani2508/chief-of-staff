"""Tokeniser, stopwords and the `Entry` result type for keyword search.

Keyword retrieval itself is in api/find/fts.py (blind index in PostgreSQL + BM25 over the candidates);
nothing is built in memory any more. `invalidate()` / `rebuild()` / `top()` stay as thin compatibility
shims so existing callers (sync, delete-all, agent ingest, eval, fixtures) keep working.

Tokeniser (PROMPT 2 Step D): lowercase, split on non-alphanumerics, keep numbers, no stemming.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

_TOKEN = re.compile(r"[a-z0-9]+")

# Not indexed and not required to match: a query is matched on its other tokens.
STOPWORDS = frozenset({
    "a", "an", "the", "my", "me", "i", "is", "are", "was", "of", "for", "to", "in", "on", "and", "or",
    "where", "what", "which", "who", "how", "when", "find", "show", "open", "get", "file", "doc",
    "document", "latest", "please", "that", "this", "with", "from", "about", "do", "does", "did", "we",
    "it", "be", "as", "at", "by", "should", "can", "many", "much",
})


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


@dataclass(frozen=True)
class Entry:
    passage_id: int
    document_id: int
    location: str
    text: str
    tokens: frozenset[str] = frozenset()  # unused now (kept for the old shape)


def invalidate() -> None:
    """No-op: the blind index lives in the database and is kept current at write time."""


def rebuild(db: Session) -> dict[str, int]:
    """No-op compatibility shim: nothing is rebuilt. Returns the indexed counts (one cheap query)."""
    from api.models import Document, Passage

    n = db.scalar(select(func.count(Passage.ntokens)))  # index-only scan on ix_passages_ntokens
    docs = db.scalar(select(func.count()).select_from(Document).where(Document.deleted_at.is_(None)))
    return {"passages": int(n or 0), "documents": int(docs or 0), "build_ms": 0}


def top(
    db: Session, query: str, *, limit: int = 50, allowed_docs: set[int] | None = None
) -> list[tuple[Entry, float]]:
    from api.find import fts

    return fts.top(db, query, limit=limit, allowed_docs=allowed_docs)
