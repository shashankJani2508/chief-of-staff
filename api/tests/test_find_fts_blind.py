"""Blind keyword index: hashing, tokenisation parity, write path, backfill, key safety, startup."""

from __future__ import annotations

import base64
import random
import string

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from api import cron
from api.config import get_settings
from api.find import blind, bm25
from api.find.index import upsert_document
from api.models import Document, Passage, Setting, utcnow
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef


def add(db: Session, sid: str, title: str, texts: list[str], *, source: str = "fixture") -> Document:
    ref = DocumentRef(source_type=source, source_id=sid, title=title, modified_at=utcnow(), path=f"Drive > {title}")
    ps = [ParsedPassage(location=f"p. {i + 1}", text=t, position=i) for i, t in enumerate(texts)]
    doc = upsert_document(db, ref, ps, personal=source != "fixture")
    db.commit()
    return doc


def matches(db: Session, doc_id: int, word: str) -> bool:
    q = text("to_tsquery('simple', :q)").bindparams(q=blind.lexeme(word))
    return bool(db.scalar(select(Passage.id).where(Passage.document_id == doc_id, Passage.tsv.bool_op("@@")(q))))


def test_hash_is_deterministic_and_keyed() -> None:
    assert blind.lexeme("finance") == blind.lexeme("finance")
    assert blind.lexeme("finance") != blind.lexeme("finances")
    lex = blind.lexeme("finance")
    assert lex.startswith("h") and len(lex) == 11 and "finance" not in lex
    key = Fernet.generate_key().decode()
    other = blind._Hasher(blind.derive_search_key(key))
    assert other.lexeme("finance") != lex  # a different key gives different lexemes
    assert blind.derive_search_key(key) == blind.derive_search_key(key + "," + Fernet.generate_key().decode())
    assert blind.derive_search_key(key) != base64.urlsafe_b64decode(key.encode())  # derived, not the raw key


def test_tokenisation_parity_with_bm25() -> None:
    s = "The Q3 2026 Valuation-model: DCF, WACC & 11.5% growth; e-mail me at A.B@x.io"
    want = [blind.lexeme(t) for t in bm25.tokenize(s) if t not in bm25.STOPWORDS]
    assert blind.index_lexemes(s) == want
    assert blind.index_lexemes("alpha beta", "gamma", "delta") == [
        blind.lexeme(t) for t in ("alpha", "beta", "gamma", "delta")
    ]


def test_postgres_keeps_hashed_lexemes_intact_with_positions(db: Session) -> None:
    rng = random.Random(7)
    alphabet = string.ascii_lowercase + string.digits
    words = {"".join(rng.choices(alphabet, k=rng.randint(1, 12))) for _ in range(4000)}
    lex = [blind.lexeme(w) for w in sorted(words)]
    out = db.scalar(text("SELECT to_tsvector('simple', :s)::text"), {"s": " ".join(lex + lex[:5])})
    assert out is not None
    got = {part.split(":")[0].strip("'") for part in out.split(" ")}
    assert got == set(lex)
    assert f"'{lex[0]}':1," in out  # a repeated token keeps both positions, so tf can be read back


def test_upsert_writes_tsv_and_title_change_refreshes(db: Session) -> None:
    doc = add(db, "d1", "Quarterly review", ["revenue grew while margins shrank"])
    row = db.execute(select(Passage.ntokens).where(Passage.document_id == doc.id)).one()
    assert row.ntokens == 5 + 2 + len(bm25.tokenize(doc.ai_description or ""))  # text + title tokens
    assert matches(db, doc.id, "revenue") and matches(db, doc.id, "quarterly")
    assert not matches(db, doc.id, "annual")
    add(db, "d1", "Annual review", ["revenue grew while margins shrank"])  # same text, new title
    assert matches(db, doc.id, "annual") and not matches(db, doc.id, "quarterly")
    assert matches(db, doc.id, "margins")


def test_changed_text_replaces_passages_and_index(db: Session) -> None:
    doc = add(db, "d1", "Notes", ["alpha beta"])
    add(db, "d1", "Notes", ["gamma delta"])
    assert matches(db, doc.id, "gamma") and not matches(db, doc.id, "alpha")


def test_backfill_fills_null_rows_within_budget_and_sets_flag(db: Session) -> None:
    add(db, "d1", "Doc one", [f"passage number {i} about topic{i}" for i in range(5)])
    db.execute(update(Passage).values(tsv=None, ntokens=None))
    db.commit()
    assert blind.unindexed_count(db) == 5
    ticks = iter([0.0, 5.0, 99.0, 99.0, 99.0])
    first = blind.reindex_pending(db, budget_s=1.0, batch=2, clock=lambda: next(ticks), commit=False)
    assert first == {"indexed": 2, "remaining": 3}  # stopped when the budget ran out
    flag = db.get(Setting, blind.PARTIAL_SETTING)
    assert flag is not None and flag.value is True
    done = blind.reindex_pending(db, budget_s=1000.0, batch=2, commit=False)
    assert done == {"indexed": 3, "remaining": 0}
    db.refresh(flag)
    assert flag.value is False
    assert blind.unindexed_count(db) == 0


def test_timer_treats_partial_index_like_other_partial_syncs(db: Session) -> None:
    db.add(Setting(key=blind.PARTIAL_SETTING, value=True))
    db.commit()
    assert "reindex_search" in cron._unfinished_sync_jobs()
    row = db.get(Setting, blind.PARTIAL_SETTING)
    assert row is not None
    row.value = False
    db.commit()
    assert "reindex_search" not in cron._unfinished_sync_jobs()


def test_job_is_registered() -> None:
    from api.scheduler import REGISTRY

    assert REGISTRY["reindex_search"].minutes == 30


def test_key_change_nulls_the_index_and_flags_a_rebuild(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = add(db, "d1", "Doc", ["alpha beta"])
    blind.ensure_search_key(db, force=True)
    row = db.get(Setting, blind.KEY_ID_SETTING)
    assert row is not None
    stored = row.value
    assert stored == blind.hasher().key_id and matches(db, doc.id, "alpha")
    assert blind.ensure_search_key(db, force=True) is False  # same key: nothing happens
    monkeypatch.setattr(get_settings(), "data_encryption_key", Fernet.generate_key().decode())
    blind.forget_verified_key()
    try:
        assert blind.ensure_search_key(db) is True
        assert blind.unindexed_count(db) == 1
        flag = db.get(Setting, blind.PARTIAL_SETTING)
        assert flag is not None and flag.value is True
        db.refresh(row)
        assert row.value != stored
        blind.reindex_pending(db, commit=False)  # the new key rebuilds every row
        assert blind.unindexed_count(db) == 0 and matches(db, doc.id, "alpha")
    finally:
        monkeypatch.undo()
        blind.forget_verified_key()


def test_startup_builds_no_index(monkeypatch: pytest.MonkeyPatch) -> None:
    import api.features  # noqa: F401
    from api import startup

    assert "bm25" not in [name for name, _ in startup.HOOKS]

    def boom(*a: object, **k: object) -> None:
        raise AssertionError("an index was built")

    monkeypatch.setattr(bm25, "rebuild", boom)
    monkeypatch.setattr(get_settings(), "scheduler_enabled", True)
    startup.on_startup()  # a hook that called bm25.rebuild would log a failure; none exists
    assert not hasattr(bm25, "_bm25") and not hasattr(bm25, "_entries")
