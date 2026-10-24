"""In-memory BM25 keyword index (rank_bm25.BM25Okapi) over every searchable passage.

Why in memory: passage text is encrypted in the database, so keyword scoring has to run on decrypted
text inside the API process. Nothing decrypted is written to disk or logs.

Each passage's tokens = its text + its document's title + AI description, so a title or meaning
match ranks every passage of that document. Tokeniser (PROMPT 2 Step D): lowercase, split on
non-alphanumerics, keep numbers, no stemming. Checked against rank_bm25 0.2.2 source:
`BM25Okapi(corpus: list[list[str]])`, `get_scores(query_tokens) -> numpy array` (one score per doc);
an empty corpus divides by zero, so it is never built empty.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Document, Passage, Setting

log = logging.getLogger("cos.find.bm25")

_TOKEN = re.compile(r"[a-z0-9]+")

# Used only to decide whether a passage "matches" at all (never removed from the BM25 corpus).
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
    tokens: frozenset[str]


_lock = threading.Lock()
_bm25: Any = None
_entries: list[Entry] = []
_built = False


def invalidate() -> None:
    """Mark the index stale; the next search rebuilds it."""
    global _built
    with _lock:
        _built = False


def rebuild(db: Session) -> dict[str, int]:
    from rank_bm25 import BM25Okapi

    global _bm25, _entries, _built
    started = time.monotonic()
    rows = db.execute(
        select(Passage, Document.title, Document.ai_description)
        .join(Document, Passage.document_id == Document.id)
        .where(Document.deleted_at.is_(None))
        .order_by(Passage.document_id, Passage.position)
    ).all()
    entries: list[Entry] = []
    corpus: list[list[str]] = []
    docs: set[int] = set()
    for p, title, about in rows:
        toks = tokenize(f"{p.text} {title} {about or ''}")
        entries.append(Entry(p.id, p.document_id, p.location, p.text, frozenset(toks)))
        corpus.append(toks)
        docs.add(p.document_id)
    index = BM25Okapi(corpus) if corpus else None
    with _lock:
        _bm25, _entries, _built = index, entries, True
    stats = {"passages": len(entries), "documents": len(docs),
             "build_ms": int((time.monotonic() - started) * 1000)}
    row = db.get(Setting, "bm25_stats")
    if row is None:
        db.add(Setting(key="bm25_stats", value=stats))
    else:
        row.value = stats
    log.info("bm25 rebuilt passages=%d documents=%d ms=%d", stats["passages"], stats["documents"],
             stats["build_ms"])
    return stats


def top(db: Session, query: str, *, limit: int = 50, allowed_docs: set[int] | None = None) -> list[tuple[Entry, float]]:
    """Top passages sharing at least one non-stopword query token, ranked by BM25 score.

    Membership is decided by token overlap, not `score > 0`: BM25Okapi's idf goes negative for terms
    in more than half the passages (always so in a tiny corpus), which would hide real matches.
    """
    with _lock:
        built = _built
    if not built:
        rebuild(db)
    q = tokenize(query)
    with _lock:
        index, entries = _bm25, _entries
    if index is None or not q:
        return []
    must = {t for t in q if t not in STOPWORDS} or set(q)
    scores = index.get_scores(q)
    ranked = sorted(
        (
            (entries[i], float(s))
            for i, s in enumerate(scores)
            if (allowed_docs is None or entries[i].document_id in allowed_docs) and must & entries[i].tokens
        ),
        key=lambda t: t[1],
        reverse=True,
    )
    return ranked[:limit]
