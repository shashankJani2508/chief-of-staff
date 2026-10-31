"""Query side of the blind index: ranking, OR semantics, filters, exclusions, decrypt-only-top-k."""

from __future__ import annotations

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from api.find import blind, bm25, fts
from api.find.index import mark_deleted, upsert_document
from api.find.search import search_documents, search_passages
from api.models import Document, Passage, utcnow
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef


def add(db: Session, sid: str, title: str, texts: list[str], *, doc_type: str | None = None) -> Document:
    ref = DocumentRef(source_type="fixture", source_id=sid, title=title, modified_at=utcnow(), path=f"Drive > {title}")
    ps = [ParsedPassage(location=f"p. {i + 1}", text=t, position=i) for i, t in enumerate(texts)]
    doc = upsert_document(db, ref, ps, personal=False)
    if doc_type:
        doc.doc_type = doc_type
    db.commit()
    return doc


def test_rare_term_outranks_common_term(db: Session) -> None:
    for i in range(12):
        add(db, f"c{i}", f"Common {i}", [f"the market analysis shows steady growth {i}"])
    rare = add(db, "r", "Rare", ["the market has one zebra mention"])
    hits = fts.top(db, "market zebra")
    assert hits[0][0].document_id == rare.id
    assert len(hits) == 13  # OR semantics: common-only passages still match
    assert hits[0][1] > hits[1][1] > 0


def test_or_semantics_and_stopwords_are_ignored(db: Session) -> None:
    a = add(db, "a", "Doc A", ["only alpha here"])
    b = add(db, "b", "Doc B", ["only beta here"])
    add(db, "c", "Doc C", ["neither of them"])
    got = {e.document_id for e, _ in fts.top(db, "where is the alpha or beta")}
    assert got == {a.id, b.id}
    assert fts.top(db, "nosuchword") == []
    assert fts.top(db, "   ") == []


def test_title_and_ai_description_are_searchable(db: Session) -> None:
    d = add(db, "t", "Zanzibar budget", ["numbers only"])
    assert [e.document_id for e, _ in fts.top(db, "zanzibar")] == [d.id]
    d.ai_description = "A summary about logistics"
    blind.refresh_document(db, d)
    db.commit()
    assert [e.document_id for e, _ in fts.top(db, "logistics")] == [d.id]


def test_doc_ids_filters_dismissed_and_deleted(db: Session) -> None:
    a = add(db, "a", "Alpha one", ["shared keyword"], doc_type="cv")
    b = add(db, "b", "Beta one", ["shared keyword"], doc_type="other")
    c = add(db, "c", "Gamma one", ["shared keyword"])

    def ids(hits: list) -> set[int]:  # type: ignore[type-arg]
        return {h.document_id for h in hits}

    assert ids(search_passages(db, "shared")) == {a.id, b.id, c.id}
    assert ids(search_passages(db, "shared", doc_ids=[a.id, b.id])) == {a.id, b.id}
    assert ids(search_passages(db, "shared", filters={"doc_type": "cv"})) == {a.id}
    b.dismissed_at = utcnow()
    db.commit()
    assert ids(search_passages(db, "shared")) == {a.id, c.id}
    mark_deleted(db, "fixture", "c")
    db.commit()
    assert ids(search_passages(db, "shared")) == {a.id}
    assert [d.document_id for d in search_documents(db, "shared")] == [a.id]
    # without an explicit allow-list the SQL itself still hides dismissed and deleted documents
    assert {e.document_id for e, _ in fts.top(db, "shared")} == {a.id}


def test_only_top_k_texts_are_decrypted(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    for i in range(40):
        add(db, f"d{i}", f"Doc {i}", [f"alpha keyword passage number {i}"])
    import api.models.base as base

    calls: list[int] = []
    real = base.decrypt

    def counting(token: str) -> str:
        calls.append(1)
        return real(token)

    monkeypatch.setattr(base, "decrypt", counting)
    hits = fts.top(db, "alpha keyword", limit=3)
    assert len(hits) == 3
    assert len(calls) == 6  # location + text of the 3 winners, nothing else
    assert all("alpha keyword passage" in e.text for e, _ in hits)


def test_search_keeps_signature_and_shape(db: Session) -> None:
    add(db, "a", "CV 2026", ["Shashank CV with finance internship"], doc_type="cv")
    ps = search_passages(db, "finance internship")
    assert ps and ps[0].ref.startswith("p_") and "internship" in ps[0].text and ps[0].score > 0
    top = bm25.top(db, "finance")
    assert top and top[0][0].location == "p. 1"


def test_unindexed_passages_are_simply_not_returned(db: Session) -> None:
    a = add(db, "a", "Doc A", ["findable word"])
    b = add(db, "b", "Doc B", ["findable word again"])
    db.execute(update(Passage).where(Passage.document_id == a.id).values(tsv=None, ntokens=None))
    db.commit()
    assert [e.document_id for e, _ in fts.top(db, "findable")] == [b.id]
