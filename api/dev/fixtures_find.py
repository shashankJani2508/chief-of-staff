"""Development fixtures for FIND: 7 clearly FICTIONAL documents (source_type "fixture").

Seeded only when settings.is_dev and settings.fixtures, idempotently (upsert by source_id), so the
FIND eval (python -m api.eval.find) and the Find/Revise tabs have something to work on. Every title
and description says it is fixture data. personal=False: none of this is Shashank's real text.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from api.config import get_settings
from api.parsing import ParsedPassage
from api.sources.base import DocumentRef
from api.startup import startup_hook

T1_FSA = "Financial Statement Analysis"
T1_CF = "Corporate Finance"


def _p(*units: tuple[str, str]) -> list[ParsedPassage]:
    return [ParsedPassage(location=loc, text=text, position=i) for i, (loc, text) in enumerate(units)]


FIXTURES: list[dict[str, Any]] = [
    {
        "id": "case_brief_pdf", "title": "Case_Brief.pdf (fixture)", "mime": "application/pdf",
        "path": "Fixture Drive › Term 1 › Corporate Finance › Case_Brief.pdf", "doc_type": "case_brief",
        "course": T1_CF, "term": "Term 1", "modified": datetime(2026, 10, 12, 9, 0, tzinfo=UTC),
        "about": "Fixture data: a fictional case brief for the Corporate Finance group case.",
        "passages": _p(
            ("p. 1", "Fixture case brief (fictional). Northwind Clinics is a mid-sized hospital chain "
                     "considering an expansion into two new cities. Your group must recommend whether "
                     "to expand and how to fund it."),
            ("p. 2", "Submission rules. The write-up must not exceed 1,500 words, excluding exhibits. "
                     "Submit one PDF per group on Nexus. Exhibits may include up to five tables."),
        ),
    },
    {
        "id": "cv_v3", "title": "Shashank_CV_v3.pdf (fixture)", "mime": "application/pdf",
        "path": "Fixture Drive › Placements › Shashank_CV_v3.pdf", "doc_type": "cv",
        "course": None, "term": None, "modified": datetime(2026, 10, 20, 14, 30, tzinfo=UTC),
        "about": "Fixture data: a fictional one-page CV, version 3.",
        "passages": _p(
            ("p. 1", "Fixture CV (fictional), version 3. MBA candidate, MESA School of Business, "
                     "2026-27. Previously a business analyst at a fictional retail company for two "
                     "years, where I led a pricing project that improved margins by 3 percentage points."),
        ),
    },
    {
        "id": "cv_v2", "title": "Shashank_CV_v2.pdf (fixture)", "mime": "application/pdf",
        "path": "Fixture Drive › Placements › Old › Shashank_CV_v2.pdf", "doc_type": "cv",
        "course": None, "term": None, "modified": datetime(2026, 9, 2, 10, 0, tzinfo=UTC),
        "about": "Fixture data: an older fictional CV, version 2.",
        "passages": _p(
            ("p. 1", "Fixture CV (fictional), version 2. MBA candidate. Business analyst at a "
                     "fictional retail company. Skills: Excel, SQL, presentations."),
        ),
    },
    {
        "id": "fsa_ratios_xlsx", "title": "FSA_Ratios.xlsx (fixture)",
        "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "path": "Fixture Drive › Term 1 › FSA › FSA_Ratios.xlsx", "doc_type": "data_sheet",
        "course": T1_FSA, "term": "Term 1", "modified": datetime(2026, 10, 15, 8, 0, tzinfo=UTC),
        "about": "Fixture data: a fictional ratio sheet for a hospital company.",
        "passages": _p(
            ('Sheet "Ratios", rows 1–5', "Ratio | FY25 | FY26\nCurrent ratio | 1.4 | 1.6\n"
                                         "Debt to equity | 0.8 | 0.7\nReturn on equity | 14% | 16%\n"
                                         "Inventory days | 32 | 29"),
        ),
    },
    {
        "id": "session4_notes", "title": "Session 4 notes - Working capital (fixture)", "mime": "text/markdown",
        "path": "Fixture Drive › Term 1 › FSA › Session 4 notes.docx", "doc_type": "session_notes",
        "course": T1_FSA, "term": "Term 1", "modified": datetime(2026, 10, 8, 12, 0, tzinfo=UTC),
        "about": "Fixture data: fictional class notes on working capital.",
        "passages": _p(
            ('Section "Working capital cycle" › para 1',
             "Cash conversion cycle = DIO + DSO − DPO. A shorter cycle means cash comes back faster."),
            ('Section "Examples" › para 1',
             "The fictional hospital in class had inventory days of 29 and receivable days of 41."),
        ),
    },
    {
        "id": "email_cv", "title": "Updated CV attached (fixture)", "mime": "message/rfc822",
        "path": "Fixture Gmail › Inbox", "doc_type": "email", "course": None, "term": None,
        "modified": datetime(2026, 10, 18, 6, 15, tzinfo=UTC),
        "about": "Fixture data: a fictional email from the Placement Cell asking for updated CVs.",
        "extra": {"from": "Placement Cell (fixture) <placement.cell@example.com>",
                  "to": "Students (fixture) <students@example.com>",
                  "reply_to": "Placement Desk (fixture) <placement.desk@example.com>"},
        "passages": _p(
            ('Email "Updated CV attached" · Placement Cell (fixture) · 18 Oct 2026',
             "Dear students, please upload your updated CV to the placement portal by Friday 31 "
             "October 2026, 6 PM. This is fixture data for testing."),
        ),
    },
    {
        "id": "meeting_dcf", "title": "Group meeting - DCF assumptions (fixture)", "mime": None,
        "path": "Fixture Granola", "doc_type": "meeting_notes", "course": T1_CF, "term": "Term 1",
        "modified": datetime(2026, 10, 16, 11, 0, tzinfo=UTC),
        "about": "Fixture data: fictional notes from a group meeting on valuation assumptions.",
        "passages": _p(
            ('Meeting "Group meeting - DCF assumptions" · 16 Oct 2026 › Discussion',
             "We discussed whether to use 11% or 12% as the discount rate. Riya will check the "
             "beta estimate. We also talked about the terminal growth rate."),
            ('Meeting "Group meeting - DCF assumptions" · 16 Oct 2026 › Next steps',
             "Meet again on Tuesday to finalise the model and split the slides."),
        ),
    },
]


def seed(db: Session) -> int:
    from api.find import blind
    from api.find.index import upsert_document

    for f in FIXTURES:
        ref = DocumentRef(source_type="fixture", source_id=f["id"], title=f["title"], modified_at=f["modified"],
                          path=f["path"], mime=f["mime"], extra=f.get("extra") or {})
        doc = upsert_document(db, ref, f["passages"], personal=False)
        # Fixed tags + description so FIND/REVISE behave the same with or without an AI key.
        doc.doc_type, doc.course, doc.term = f["doc_type"], f["course"], f["term"]
        doc.tags_locked = True
        doc.ai_description = f["about"]
        doc.described_hash = doc.content_hash
        blind.refresh_document(db, doc)  # the fixed description is part of the keyword index
    db.flush()
    return len(FIXTURES)


@startup_hook("fixtures_find")
def _seed_on_startup(db: Session) -> None:
    s = get_settings()
    if s.is_dev and s.fixtures:
        seed(db)
