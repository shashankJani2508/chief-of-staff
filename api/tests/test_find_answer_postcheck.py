"""ask_docs: the code post-check refuses made-up quotes and non-retrieved citations; refusal is exact."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy.orm import Session

from api.config import REFUSAL
from api.find import bm25
from api.find.answer import PAID_KEY_MESSAGE, answer_question
from api.find.index import upsert_document
from api.models import Document
from api.parsing import ParsedPassage
from api.schemas import AnswerResult, MessageResult, RefusalResult
from api.sources.base import DocumentRef

RULE = "The write-up must not exceed 1,500 words, excluding exhibits."


@pytest.fixture(autouse=True)
def _fresh_bm25() -> Iterator[None]:
    bm25.invalidate()
    yield
    bm25.invalidate()


def seed(db: Session, source: str = "fixture") -> tuple[Document, int]:
    ref = DocumentRef(source_type=source, source_id="brief", title="Case_Brief.pdf")
    doc = upsert_document(db, ref, [ParsedPassage("p. 1", "Intro to the case.", 0),
                                    ParsedPassage("p. 2", f"Submission rules. {RULE}", 1)],
                          personal=source != "fixture")
    db.commit()
    return doc, doc.passages[1].id


def test_valid_answer_passes_post_check(db: Session, fake_llm: Any) -> None:
    _, pid = seed(db)
    fake_llm.push({"present": True, "answer": "At most 1,500 words, excluding exhibits.",
                   "citations": [{"passage_id": f"p_{pid}", "quote": RULE}]})
    res = answer_question(db, "What is the word limit for the write-up?")
    assert isinstance(res, AnswerResult)
    q = res.item.description.quotes[0]
    assert (q.doc_title, q.location, q.text) == ("Case_Brief.pdf", "p. 2", RULE)
    assert fake_llm.calls[-1]["tier"] == "smart" and fake_llm.calls[-1]["personal"] is False


def test_made_up_quote_is_refused(db: Session, fake_llm: Any) -> None:
    _, pid = seed(db)
    fake_llm.push({"present": True, "answer": "2,000 words.",
                   "citations": [{"passage_id": f"p_{pid}", "quote": "The write-up must not exceed 2,000 words."}]})
    res = answer_question(db, "What is the word limit for the write-up?")
    assert isinstance(res, RefusalResult) and res.text == REFUSAL == "Not found in the documents provided."


def test_citation_to_non_retrieved_passage_is_refused(db: Session, fake_llm: Any) -> None:
    seed(db)
    fake_llm.push({"present": True, "answer": "1,500 words.", "citations": [{"passage_id": "p_99999", "quote": RULE}]})
    assert isinstance(answer_question(db, "word limit for the write-up"), RefusalResult)


def test_present_false_and_no_citations_refused(db: Session, fake_llm: Any) -> None:
    _, pid = seed(db)
    fake_llm.push({"present": False, "answer": None, "citations": []})
    assert isinstance(answer_question(db, "word limit write-up"), RefusalResult)
    fake_llm.push({"present": True, "answer": "1,500 words.", "citations": []})
    assert isinstance(answer_question(db, "word limit write-up"), RefusalResult)
    short = [{"passage_id": f"p_{pid}", "quote": "1,500 words"}]
    fake_llm.push({"present": True, "answer": "1,500.", "citations": short})
    assert isinstance(answer_question(db, "word limit write-up"), RefusalResult)  # quote under 5 words


def test_nothing_retrieved_is_refused_without_llm(db: Session, fake_llm: Any) -> None:
    seed(db)
    fake_llm.calls.clear()
    assert isinstance(answer_question(db, "zzqx qqzz"), RefusalResult)
    assert fake_llm.calls == []


def test_real_source_passages_never_sent_on_free_tier(db: Session, fake_llm: Any) -> None:
    seed(db, source="drive")
    fake_llm.calls.clear()
    res = answer_question(db, "What is the word limit for the write-up?")
    assert isinstance(res, MessageResult) and res.text == PAID_KEY_MESSAGE
    assert fake_llm.calls == []
