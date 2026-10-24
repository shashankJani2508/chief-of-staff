"""Development fixture: the one "answer" item PROMPT 0 asks for (deadlines, events and files come from
the remind and find fixtures).

Seeded only when settings.is_dev and settings.fixtures, idempotently (upsert by source_id), and never
un-dismissed. The answer is evidence-gated by code like a real one: its quote is checked verbatim
against the find feature's fixture passage, and nothing is seeded if that check fails.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.find.verify import verify_quote
from api.models import Item
from api.startup import startup_hook

log = logging.getLogger("cos.fixtures")

ANSWER_ID = "answer_case_word_limit"
ANSWER_TITLE = "The group case write-up must not exceed 1,500 words, excluding exhibits."
SOURCE_DOC_ID = "case_brief_pdf"
SOURCE_LOCATION = "p. 2"
QUOTE = "The write-up must not exceed 1,500 words, excluding exhibits."


def _source_passage() -> tuple[str, str] | None:
    """(document title, passage text) from the find fixtures, or None if they are not installed."""
    try:
        from api.dev.fixtures_find import FIXTURES
    except ImportError:
        return None
    for f in FIXTURES:
        if f.get("id") == SOURCE_DOC_ID:
            for p in f.get("passages", []):
                if p.location == SOURCE_LOCATION:
                    return str(f["title"]), str(p.text)
    return None


def seed(db: Session) -> int:
    found = _source_passage()
    if found is None or not verify_quote(QUOTE, found[1]):
        log.warning("fixture answer skipped: source passage missing or quote not verbatim")
        return 0
    doc_title = found[0]
    payload = {
        "fields": [{"label": "Asked", "value": "What is the word limit for the group case?"}],
        "quotes": [{"text": QUOTE, "doc_title": doc_title, "location": SOURCE_LOCATION}],
        "tags": ["Corporate Finance", "Term 1"],
        "note": "Fixture data (development only)",
    }
    item = db.scalars(select(Item).where(Item.source_type == "fixture", Item.source_id == ANSWER_ID)).first()
    if item is None:
        db.add(Item(kind="answer", source_type="fixture", source_id=ANSWER_ID, title=ANSWER_TITLE, payload=payload))
    else:  # keep dismissed_at as it is: a deleted fixture stays deleted
        item.title, item.payload = ANSWER_TITLE, payload
    db.flush()
    return 1


@startup_hook("fixtures_core")
def _seed_on_startup(db: Session) -> None:
    s = get_settings()
    if s.is_dev and s.fixtures:
        seed(db)
