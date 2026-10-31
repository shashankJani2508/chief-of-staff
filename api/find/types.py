"""Search result types and the function signatures other features import from FIND.

Implemented in api/find/search.py (FIND feature):

    search_passages(db, query, *, limit=50, doc_ids=None, filters=None) -> list[ScoredPassage]
        hybrid keyword BM25 over the blind index (api/find/fts.py) top-50 + pgvector top-50, merged by RRF (k=60)
    search_documents(db, query, *, limit=10, doc_ids=None, filters=None) -> list[ScoredDocument]
        passages grouped by document, with title/AI-description boosts. No LLM call.

Both exclude dismissed and source-deleted documents. `doc_ids` restricts the search (used by
"search inside this pack"). Filters keys: source_type, doc_type, course, term, since, until.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ScoredPassage:
    passage_id: int
    document_id: int
    location: str
    text: str  # decrypted, in memory only
    score: float

    @property
    def ref(self) -> str:
        return f"p_{self.passage_id}"


@dataclass
class ScoredDocument:
    document_id: int
    title: str
    source_type: str
    doc_type: str | None
    modified_at: datetime | None
    score: float
    best_passages: list[ScoredPassage] = field(default_factory=list)
