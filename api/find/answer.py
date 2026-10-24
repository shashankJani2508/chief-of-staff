"""Presence-checked, cited answers (PROMPT 2 Step F).

One structured LLM call (tier smart) over the top 8 retrieved passages, then a MANDATORY post-check
in code. Any failed check returns the exact refusal line; a confident wrong answer is the worst bug,
so the check never trusts the model:
  1. present is true   2. at least 1 citation   3. every passage_id was retrieved
  4. every quote is an exact substring of that passage (whitespace + quote normalisation only)
     and 5-40 words long.
"""

from __future__ import annotations

import hashlib
import logging

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import MAX_ANSWER_PASSAGES, get_settings
from api.find.search import search_passages
from api.find.types import ScoredPassage
from api.find.verify import quote_word_count, verify_quote
from api.llm import LLMError, PersonalDataBlocked, get_llm
from api.models import Document
from api.schemas import (
    AnswerResult,
    CommandResultOut,
    DescQuote,
    Description,
    ItemOut,
    MessageResult,
    RefusalResult,
)

log = logging.getLogger("cos.find.answer")

PAID_KEY_MESSAGE = "AI answers over your own files need a paid-tier Gemini key. Settings → AI."
AI_DOWN_MESSAGE = "Couldn't reach the AI just now. Try again in a minute."

# PROMPT 2 Step F system prompt, used as written (formatting only).
SYSTEM = (
    "You check whether the passages below directly and specifically answer the user's question.\n"
    'Set "present" to true ONLY if at least one passage states the answer explicitly.\n'
    'Set "present" to false if the passages are only related, only imply the answer, would need '
    "outside knowledge, would need guessing, or would need you to combine facts in a way the "
    "passages do not state.\n"
    'If "present" is true: write the answer in at most 2 sentences, using only facts in the '
    'passages. Add one citation per fact. Each "quote" must be copied character-for-character from '
    "the passage, 5 to 40 words long.\n"
    'If "present" is false: set "answer" to null and "citations" to [].\n'
    "Return JSON only."
)


class Citation(BaseModel):
    passage_id: str
    quote: str


class PresenceOut(BaseModel):
    present: bool
    answer: str | None = None
    citations: list[Citation] = Field(default_factory=list)


def build_prompt(question: str, passages: list[ScoredPassage], titles: dict[int, str]) -> str:
    blocks = [
        f'[{p.ref}] Document: "{titles.get(p.document_id, "")}" · Location: {p.location}\n{p.text}'
        for p in passages
    ]
    return f"Question: {question}\n\nPassages:\n\n" + "\n\n".join(blocks)


def _norm_ref(pid: str) -> str:
    pid = pid.strip().strip("[]")
    return f"p_{pid}" if pid.isdigit() else pid


def post_check(out: PresenceOut, passages: list[ScoredPassage]) -> list[tuple[ScoredPassage, str]] | None:
    """Returns the verified (passage, quote) pairs, or None when the answer must be refused."""
    if not out.present or not (out.answer or "").strip() or not out.citations:
        return None
    by_ref = {p.ref: p for p in passages}
    verified: list[tuple[ScoredPassage, str]] = []
    for c in out.citations:
        p = by_ref.get(_norm_ref(c.passage_id))
        if p is None:
            return None
        if not verify_quote(c.quote, p.text) or not 5 <= quote_word_count(c.quote) <= 40:
            return None
        verified.append((p, c.quote.strip()))
    return verified


def answer_question(db: Session, question: str, *, doc_ids: list[int] | None = None) -> CommandResultOut:
    passages = search_passages(db, question, limit=MAX_ANSWER_PASSAGES, doc_ids=doc_ids)
    if not passages:
        return RefusalResult()
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.id.in_({p.document_id for p in passages})))}
    personal = any(docs[p.document_id].source_type != "fixture" for p in passages if p.document_id in docs)
    if personal and not get_settings().personal_data_to_llm_allowed:
        return MessageResult(text=PAID_KEY_MESSAGE)  # nothing is sent
    titles = {did: d.title for did, d in docs.items()}
    try:
        out = get_llm().generate_json(
            purpose="ask_docs", system=SYSTEM, prompt=build_prompt(question, passages, titles),
            schema=PresenceOut, personal=personal, tier="smart",
        )
    except PersonalDataBlocked:
        return MessageResult(text=PAID_KEY_MESSAGE)
    except LLMError as exc:
        log.warning("ask_docs llm failed type=%s", type(exc).__name__)
        return MessageResult(text=AI_DOWN_MESSAGE)
    verified = post_check(out, passages)
    if verified is None:
        log.info("ask_docs refused present=%s citations=%d", out.present, len(out.citations))
        return RefusalResult()
    quotes = []
    for p, q in verified:
        d = docs[p.document_id]
        quotes.append(DescQuote(text=q, doc_title=d.title, location=p.location,
                                link=d.link if d.source_type != "laptop" else None,
                                laptop_only=d.source_type == "laptop"))
    answer = (out.answer or "").strip()
    fixture = all(docs[p.document_id].source_type == "fixture" for p, _ in verified)
    item_id = "answer_" + hashlib.sha256(f"{question}|{answer}".encode()).hexdigest()[:12]
    return AnswerResult(item=ItemOut(
        id=item_id, kind="answer", title=answer, fixture=fixture,
        description=Description(quotes=quotes, note="Fixture data (development only)" if fixture else None),
    ))
