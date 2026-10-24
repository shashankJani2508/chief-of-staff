"""Index + hybrid search: RRF order, deleted/dismissed docs hidden, privacy gate, no LLM in find_file."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.embeddings import LocalHashEmbedder, set_embedder
from api.find import bm25
from api.find.index import document_to_item, mark_deleted, upsert_document
from api.find.search import rrf, search_documents, search_passages
from api.handlers import HandlerRequest, dispatch
from api.llm import PersonalDataBlocked
from api.models import Document, Passage, utcnow
from api.parsing import ParsedPassage
from api.schemas import ItemsResult
from api.sources.base import DocumentRef


@pytest.fixture(autouse=True)
def _fresh_bm25() -> Iterator[None]:
    bm25.invalidate()
    yield
    bm25.invalidate()


def add(db: Session, sid: str, title: str, texts: list[str], *, source: str = "fixture") -> Document:
    ref = DocumentRef(source_type=source, source_id=sid, title=title, modified_at=utcnow(),
                      path=f"Drive › {title}", link="https://example.test/doc" if source == "drive" else None)
    ps = [ParsedPassage(location=f"p. {i + 1}", text=t, position=i) for i, t in enumerate(texts)]
    doc = upsert_document(db, ref, ps, personal=source != "fixture")
    db.commit()
    return doc


def test_rrf_merge_order() -> None:
    scores = rrf([[1, 2, 3], [3, 1, 4]], k=60)
    order = sorted(scores, key=lambda k: scores[k], reverse=True)
    assert order == [1, 3, 2, 4]
    assert scores[1] == pytest.approx(1 / 61 + 1 / 62)


def test_search_finds_and_ranks_by_title(db: Session, fake_llm: Any) -> None:
    add(db, "a", "Case_Brief.pdf", ["The write-up must not exceed 1,500 words, excluding exhibits."])
    add(db, "b", "Shashank_CV_v3.pdf", ["MBA candidate business analyst pricing project"])
    hits = search_documents(db, "where is my CV")
    assert hits and hits[0].title == "Shashank_CV_v3.pdf"
    ps = search_passages(db, "how many words write-up")
    assert ps and ps[0].location == "p. 1" and "1,500 words" in ps[0].text


def test_deleted_source_doc_disappears(db: Session, fake_llm: Any) -> None:
    add(db, "a", "Ratios sheet", ["current ratio debt equity"])
    assert search_documents(db, "ratio")
    mark_deleted(db, "fixture", "a")
    db.commit()
    assert search_documents(db, "ratio") == []
    assert db.scalars(select(Document)).first() is not None  # row kept


def test_dismissed_stays_hidden_after_reupsert(db: Session, fake_llm: Any) -> None:
    doc = add(db, "a", "Ratios sheet", ["current ratio debt equity"])
    doc.dismissed_at = utcnow()
    db.commit()
    assert search_documents(db, "ratio") == []
    add(db, "a", "Ratios sheet", ["current ratio debt equity, now changed"])
    assert db.get(Document, doc.id).dismissed_at is not None  # type: ignore[union-attr]
    assert search_documents(db, "ratio") == []


class BlockingEmbedder(LocalHashEmbedder):
    name = "blocking"

    def embed_documents(self, items: list[tuple[str, str]], *, personal: bool) -> list[list[float]]:
        if personal:
            raise PersonalDataBlocked("blocked")
        return super().embed_documents(items, personal=personal)


def test_privacy_gate_real_doc_no_llm_and_null_embedding(db: Session, fake_llm: Any) -> None:
    set_embedder(BlockingEmbedder(768))
    doc = add(db, "drive1", "Real notes.docx", ["private working capital notes"], source="drive")
    assert fake_llm.calls == []  # nothing sent to the LLM for real source text
    p = db.scalars(select(Passage).where(Passage.document_id == doc.id)).one()
    assert p.embedding is None and doc.ai_description is None
    # still findable by keyword (BM25 only)
    assert search_documents(db, "working capital")[0].document_id == doc.id


def test_unchanged_content_is_not_redescribed(db: Session, fake_llm: Any) -> None:
    fake_llm.push({"description": "A fixture brief.", "doc_type": "case_brief", "course": None,
                   "term": None, "project": None})
    doc = add(db, "a", "Brief", ["some brief text here"])
    assert doc.ai_description == "A fixture brief." and doc.doc_type == "case_brief"
    calls = len(fake_llm.calls)
    add(db, "a", "Brief renamed", ["some brief text here"])
    assert len(fake_llm.calls) == calls


def test_find_file_makes_no_llm_call_and_renders_rows(db: Session, fake_llm: Any) -> None:
    add(db, "a", "Shashank_CV_v3.pdf", ["MBA candidate"])
    fake_llm.calls.clear()
    res = dispatch(HandlerRequest(db=db, text="where is my CV", intent="find_file", entities={"query": "CV"}))
    assert isinstance(res, ItemsResult) and res.items[0].title == "Shashank_CV_v3.pdf"
    assert fake_llm.calls == []
    item = res.items[0]
    assert item.kind == "file" and item.meta and item.meta.startswith("edited ")
    assert item.dismiss_url and item.fixture
    empty = dispatch(HandlerRequest(db=db, text="zzqx", intent="find_file", entities={}))
    assert isinstance(empty, ItemsResult) and empty.empty_text == 'Nothing matched "zzqx".'


def test_document_to_item_laptop_link(db: Session, fake_llm: Any) -> None:
    doc = add(db, "l1", "Essay.docx", ["text"], source="laptop")
    item = document_to_item(doc)
    assert item.description.links[0].label == "On your laptop"
    assert item.description.links[0].laptop_path == "Drive › Essay.docx"
