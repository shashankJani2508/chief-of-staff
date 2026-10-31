"""Benchmark (not run in CI): COS_BENCH=1 pytest api/tests/test_find_fts_bench.py -s

Synthetic corpus of ~20,000 passages of ~450 words; prints index size per passage and query latency."""

from __future__ import annotations

import os
import random
import time

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from api.find import blind, fts
from api.models import Document, Passage

pytestmark = pytest.mark.skipif(not os.environ.get("COS_BENCH"), reason="benchmark; set COS_BENCH=1")


def test_bench_blind_index(db: Session) -> None:
    rng = random.Random(1)
    vocab = [f"w{i}x" for i in range(30000)]
    weights = [1.0 / (i + 1) for i in range(len(vocab))]  # zipf-like: a few common words, a long tail
    docs = 1000
    db.execute(insert(Document), [
        {"source_type": "fixture", "source_id": f"b{i}", "title": f"Bench {i}", "tags_locked": False}
        for i in range(docs)
    ])
    ids = list(db.scalars(select(Document.id)))
    t0 = time.perf_counter()
    for start in range(0, 20000, 1000):
        rows = []
        for j in range(start, start + 1000):
            words = rng.choices(vocab, weights, k=450)
            rows.append({"document_id": ids[j % docs], "location": f"p. {j}", "text": " ".join(words), "position": j})
        db.execute(insert(Passage), rows)
    db.commit()
    print(f"\ninserted 20000 passages in {time.perf_counter() - t0:.1f}s")
    t0 = time.perf_counter()
    stats = blind.reindex_pending(db, budget_s=3600, batch=300)
    db.commit()
    print(f"backfill: {stats} in {time.perf_counter() - t0:.1f}s")
    tsv_bytes = db.scalar(select(func.sum(func.pg_column_size(Passage.tsv))))
    gin = db.scalar(text("SELECT pg_relation_size('ix_passages_tsv')"))
    print(f"tsv column: {tsv_bytes / 20000:.0f} B/passage; GIN index: {gin / 20000:.0f} B/passage ({gin / 1e6:.1f} MB)")
    for q in ("w5x", "w0x w1x w2x", "w100x w2500x w29000x", "w3x w30x w300x w3000x"):
        fts.top(db, q)  # warm
        lat = []
        for _ in range(5):
            t0 = time.perf_counter()
            hits = fts.top(db, q)
            lat.append((time.perf_counter() - t0) * 1000)
        print(f"query {q!r}: {len(hits)} hits, median {sorted(lat)[2]:.0f} ms, max {max(lat):.0f} ms")
