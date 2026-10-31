"""Keyword retrieval over the blind index (api/find/blind.py): PostgreSQL finds candidates, Python
scores them with BM25 using real corpus statistics, and only the winners are loaded and decrypted.

1. Query tokens (non-stopwords, else all) -> keyed-hash lexemes.
2. Candidates = passages whose `tsv` matches ANY lexeme (OR, as the old "token overlap" rule), within the
   eligible documents, best `ts_rank_cd` first, capped at CANDIDATES. Only a bounded pool is ranked:
   every passage holding a rare query term (document frequency <= CANDIDATES) plus a sample of those
   holding only common terms, so cost does not grow with the number of matches. Passages holding a
   rare term are always preferred, so a rare word is never crowded out.
3. BM25 (k1=1.5, b=0.75, idf = ln(1 + (N - df + 0.5) / (df + 0.5))) with N and the average length from
   the index itself, df from the GIN index, and tf read from the position lists of the candidate's tsv.
4. Top `limit` passages -> text/location loaded and decrypted. Nothing else is ever decrypted.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from sqlalchemy import BigInteger, Text, any_, bindparam, case, cast, func, literal_column, select, union
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from api.find import blind
from api.find.bm25 import STOPWORDS, Entry, tokenize
from api.models import Document, Passage

log = logging.getLogger("cos.find.fts")

CANDIDATES = 300
POOL_RARE = 1500  # most passages ranked for rare terms
POOL_COMMON = 1500  # most passages ranked when only common terms match
DF_CAP = 5000  # document frequency saturates here
K1 = 1.5
B = 0.75


def query_lexemes(query: str) -> list[str]:
    """Unique lexemes of the query's non-stopword tokens (all tokens if every one is a stopword)."""
    toks = tokenize(query)
    must = [t for t in toks if t not in STOPWORDS] or toks
    seen: dict[str, None] = {}
    for t in must:
        seen.setdefault(blind.lexeme(t), None)
    return list(seen)


def bm25_score(tf: dict[str, int], df: dict[str, int], *, n: int, dl: int, avgdl: float) -> float:
    score = 0.0
    for lex, f in tf.items():
        d = df[lex]
        idf = math.log(1.0 + (n - d + 0.5) / (d + 0.5))
        score += idf * (f * (K1 + 1.0)) / (f + K1 * (1.0 - B + B * dl / avgdl))
    return score


def _match(lexemes: list[str]) -> Any:
    return Passage.tsv.bool_op("@@")(func.to_tsquery("simple", " | ".join(lexemes)))


def top(
    db: Session, query: str, *, limit: int = 50, allowed_docs: set[int] | None = None
) -> list[tuple[Entry, float]]:
    """Top passages sharing at least one non-stopword query token, ranked by BM25."""
    lexes = query_lexemes(query)
    if not lexes or (allowed_docs is not None and not allowed_docs):
        return []
    if allowed_docs is None:
        allowed_docs = set(db.scalars(
            select(Document.id).where(Document.deleted_at.is_(None), Document.dismissed_at.is_(None))))
        if not allowed_docs:
            return []
    # PostgreSQL cannot see how selective a hashed lexeme is, nor that reading `tsv` means decompressing
    # a TOAST value, so it prefers a sequential scan (hundreds of ms). Steer it to the GIN index for the
    # duration of this search only (transaction-local), then put the setting back.
    db.execute(select(func.set_config("enable_seqscan", "off", True)))
    out = _top(db, lexes, limit, allowed_docs)  # on an error the rollback ends the local setting too
    db.execute(select(func.set_config("enable_seqscan", "on", True)))
    missing = blind.unindexed_count(db)
    if missing:
        log.info("keyword search ran with unindexed passages=%d", missing)
    return out


def _top(db: Session, lexes: list[str], limit: int, allowed_docs: set[int]) -> list[tuple[Entry, float]]:
    blind.ensure_search_key(db)

    n, total = db.execute(select(func.count(Passage.ntokens), func.sum(Passage.ntokens))).one()
    if not n or not total:
        return []
    avgdl = float(total) / n

    # Document frequency from the GIN index. Saturates at DF_CAP: counting a word that is in most passages
    # would read (and decompress) most of the table, and its idf is small whatever its exact value.
    dfs = db.execute(select(*[
        select(func.count()).select_from(
            select(literal_column("1")).select_from(Passage).where(_match([lx])).limit(DF_CAP).subquery()
        ).scalar_subquery()
        for lx in lexes
    ])).one()
    df = {lx: int(c) for lx, c in zip(lexes, dfs, strict=True) if c}
    if not df:
        return []
    present = list(df)
    rare = [lx for lx in present if df[lx] <= CANDIDATES]
    common = [lx for lx in present if df[lx] > CANDIDATES]

    # `+ 0` keeps the planner from walking the document_id btree (which would read and decompress `tsv`
    # of every passage of every document) instead of the GIN index.
    docs = bindparam("docs", sorted(allowed_docs), type_=ARRAY(BigInteger))
    flt: list[Any] = [(Passage.document_id + 0) == any_(docs)]
    # Pool: every passage holding a rare term, plus a bounded sample (newest first) of those holding only
    # common terms. Ranking runs on the pool, never on all matches.
    parts = []
    if rare:
        parts.append(select(Passage.id.label("id")).where(_match(rare), *flt).limit(POOL_RARE))
    if common:
        parts.append(select(Passage.id.label("id")).where(_match(common), *flt)
                     .order_by(Passage.id.desc()).limit(POOL_COMMON))
    pool = union(*parts).subquery()

    q_all = func.to_tsquery("simple", " | ".join(present))
    order: list[Any] = []
    if rare:
        order.append(case((_match(rare), 1), else_=0).desc())
    order += [func.ts_rank_cd(Passage.tsv, q_all).desc(), Passage.id]
    sub = (
        select(Passage.id.label("id"), Passage.document_id.label("document_id"),
               Passage.ntokens.label("ntokens"), Passage.tsv.label("tsv"))
        .where(Passage.id.in_(select(pool.c.id)))
        .order_by(*order).limit(CANDIDATES).subquery()
    )

    as_text = cast(sub.c.tsv, Text)
    pos_cols = [
        func.regexp_match(as_text, f"'{lx}':([0-9A-D,]+)", type_=ARRAY(Text))[1].label(f"t{i}")
        for i, lx in enumerate(present)
    ]
    rows = db.execute(select(sub.c.id, sub.c.document_id, sub.c.ntokens, *pos_cols)).all()

    scored: list[tuple[float, int, int]] = []
    for row in rows:
        tf = {lx: row[3 + i].count(",") + 1 for i, lx in enumerate(present) if row[3 + i]}
        if not tf:
            continue
        s = bm25_score(tf, df, n=int(n), dl=int(row.ntokens or 0), avgdl=avgdl)
        scored.append((s, row.id, row.document_id))
    scored.sort(key=lambda t: (-t[0], t[1]))
    best = scored[:limit]
    if not best:
        return []

    texts = {
        p.id: p for p in db.execute(
            select(Passage.id, Passage.document_id, Passage.location, Passage.text)
            .where(Passage.id.in_([pid for _, pid, _ in best]))
        )
    }
    out: list[tuple[Entry, float]] = []
    for s, pid, did in best:
        p = texts.get(pid)
        if p is not None:
            out.append((Entry(pid, did, p.location, p.text), s))
    return out


__all__ = ["CANDIDATES", "bm25_score", "query_lexemes", "top"]
