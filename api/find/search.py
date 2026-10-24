"""Hybrid search (PROMPT 2 Step E): BM25 top 50 + pgvector cosine top 50, merged by Reciprocal
Rank Fusion (score = sum 1 / (RRF_K + rank), rank 1-based). No LLM call anywhere in this module.

Dismissed and source-deleted documents are excluded in SQL before ranking, so a hidden document
can never surface. The query embedding uses personal=False: it is command-box text, not source text.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import RRF_K
from api.embeddings import get_embedder
from api.find import bm25
from api.find.types import ScoredDocument, ScoredPassage
from api.llm import LLMError
from api.models import Document, Passage

log = logging.getLogger("cos.find.search")

CANDIDATES = 50
# Vector hits farther than this cosine distance are noise, not matches (otherwise every query
# "matches" every document). Calibrated on the 7 fixture docs with gemini-embedding-2 @ 768: relevant
# hits 0.25-0.29, unrelated queries >= 0.45. UNVERIFIED on real data; revisit once real files are indexed.
VECTOR_MAX_DISTANCE = 0.35
# Documents whose scores are within this fraction of each other are a tie for practical purposes
# (e.g. "my CV" scoring CV_v2 0.4% above CV_v3); inside a tie the most recently modified wins.
NEAR_TIE_REL = 0.05
# A query naming a CV wants the current one: every CV row is listed newest first.
CV_WORDS = {"cv", "cvs", "resume", "resumes", "résumé", "résumés"}


def rrf(rankings: list[list[int]], k: int = RRF_K) -> dict[int, float]:
    """Reciprocal Rank Fusion over ranked id lists."""
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, pid in enumerate(ranking, start=1):
            scores[pid] += 1.0 / (k + rank)
    return dict(scores)


def eligible_documents(db: Session, *, doc_ids: list[int] | None, filters: dict[str, Any] | None) -> set[int]:
    q = select(Document.id).where(Document.dismissed_at.is_(None), Document.deleted_at.is_(None))
    if doc_ids is not None:
        q = q.where(Document.id.in_(doc_ids))
    f = filters or {}
    for key in ("source_type", "doc_type", "course", "term"):
        if f.get(key):
            q = q.where(getattr(Document, key) == f[key])
    if f.get("since"):
        q = q.where(Document.modified_at >= f["since"])
    if f.get("until"):
        q = q.where(Document.modified_at < f["until"])
    return set(db.scalars(q))


def _vector_top(db: Session, query: str, allowed: set[int]) -> list[int]:
    try:
        qvec = get_embedder().embed_query(query, personal=False)
    except LLMError as exc:
        log.warning("query embed failed type=%s", type(exc).__name__)
        return []
    dist = Passage.embedding.cosine_distance(qvec)
    rows = db.scalars(
        select(Passage.id)
        .where(Passage.embedding.is_not(None), Passage.document_id.in_(allowed), dist <= VECTOR_MAX_DISTANCE)
        .order_by(dist)
        .limit(CANDIDATES)
    ).all()
    return list(rows)


def search_passages(
    db: Session, query: str, *, limit: int = 50, doc_ids: list[int] | None = None,
    filters: dict[str, Any] | None = None,
) -> list[ScoredPassage]:
    if not query.strip():
        return []
    allowed = eligible_documents(db, doc_ids=doc_ids, filters=filters)
    if not allowed:
        return []
    kw = bm25.top(db, query, limit=CANDIDATES, allowed_docs=allowed)
    vec = _vector_top(db, query, allowed)
    fused = rrf([[e.passage_id for e, _ in kw], vec])
    ordered = sorted(fused, key=lambda pid: fused[pid], reverse=True)[:limit]
    known = {e.passage_id: e for e, _ in kw}
    missing = [pid for pid in ordered if pid not in known]
    loaded = {p.id: p for p in db.scalars(select(Passage).where(Passage.id.in_(missing)))} if missing else {}
    out: list[ScoredPassage] = []
    for pid in ordered:
        if pid in known:
            e = known[pid]
            out.append(ScoredPassage(pid, e.document_id, e.location, e.text, fused[pid]))
        elif pid in loaded:
            p = loaded[pid]
            out.append(ScoredPassage(pid, p.document_id, p.location, p.text, fused[pid]))
    return out


def _overlap(query_tokens: set[str], text: str | None) -> float:
    if not query_tokens or not text:
        return 0.0
    return len(query_tokens & set(bm25.tokenize(text))) / len(query_tokens)


def search_documents(
    db: Session, query: str, *, limit: int = 10, doc_ids: list[int] | None = None,
    filters: dict[str, Any] | None = None,
) -> list[ScoredDocument]:
    passages = search_passages(db, query, limit=100, doc_ids=doc_ids, filters=filters)
    if not passages:
        return []
    grouped: dict[int, list[ScoredPassage]] = defaultdict(list)
    for p in passages:
        grouped[p.document_id].append(p)
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.id.in_(list(grouped))))}
    qtok = {t for t in bm25.tokenize(query) if t not in bm25.STOPWORDS} or set(bm25.tokenize(query))
    boost = 1.0 / (RRF_K + 1)  # one top-rank's worth
    scored: list[ScoredDocument] = []
    for did, ps in grouped.items():
        d = docs.get(did)
        if d is None:
            continue
        score = ps[0].score + 0.1 * sum(p.score for p in ps[1:3])
        score += 2 * boost * _overlap(qtok, d.title) + boost * _overlap(qtok, d.ai_description)
        scored.append(ScoredDocument(did, d.title, d.source_type, d.doc_type, d.modified_at, score, ps[:3]))
    scored.sort(key=lambda s: (s.score, _ts(s)), reverse=True)
    ranked = prefer_recent_near_ties(scored)
    if (filters or {}).get("doc_type") == "cv" or CV_WORDS & set(bm25.tokenize(query)):
        ranked = cv_newest_first(ranked)
    return ranked[:limit]


def _ts(s: ScoredDocument) -> float:
    return s.modified_at.timestamp() if s.modified_at else 0.0


def prefer_recent_near_ties(ranked: list[ScoredDocument], rel: float = NEAR_TIE_REL) -> list[ScoredDocument]:
    """Input sorted by score desc. Runs of documents within `rel` of the run's top score are
    re-ordered newest first; the order between runs is unchanged."""
    out: list[ScoredDocument] = []
    i = 0
    while i < len(ranked):
        top = ranked[i].score
        j = i + 1
        while j < len(ranked) and ranked[j].score >= top * (1 - rel):
            j += 1
        out.extend(sorted(ranked[i:j], key=_ts, reverse=True))
        i = j
    return out


def cv_newest_first(ranked: list[ScoredDocument]) -> list[ScoredDocument]:
    """The slots held by CV documents are refilled with those CVs newest first; other rows keep
    their place."""
    cvs = iter(sorted((s for s in ranked if s.doc_type == "cv"), key=_ts, reverse=True))
    return [next(cvs) if s.doc_type == "cv" else s for s in ranked]
