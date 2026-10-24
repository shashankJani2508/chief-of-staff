"""Interview prep: latest CV first, fixed groups, no web group, calendar chips, ask when missing, cache."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from api.handlers import HandlerRequest, dispatch
from api.models import Item
from api.revise.interview import build_interview_pack, company_from_event_title, parse_company_role
from api.revise.keypoints import Bullet, BulletsOut
from api.schemas import ChipsResult, MessageResult, PackResult
from api.tests.test_revise_packs import _doc


def _seed(db: Session) -> dict[str, Any]:
    return {
        "cv_old": _doc(db, "cv2", "CV_v2.pdf", "cv", course=None, term=None, day=2,
                       texts=("Business analyst. Skills: Excel, SQL.",)),
        "cv_new": _doc(db, "cv3", "CV_v3.pdf", "cv", course=None, term=None, day=20,
                       texts=("Led a pricing project that improved margins by 3 percentage points.",)),
        "cv_mid": _doc(db, "cvx", "CV_v2b.pdf", "cv", course=None, term=None, day=9),
        "mail": _doc(db, "e1", "Shortlist update", "email", course=None, term=None, day=15,
                     texts=("Congratulations, Northwind Analytics has shortlisted you for round two.",)),
        "notes": _doc(db, "in1", "Interview notes - Contoso", "interview_notes", course=None, term=None, day=5,
                      texts=("They asked me to size the market for electric scooters.",
                             "Prepare a story about leading a team under pressure.")),
        "unrelated": _doc(db, "u1", "Lunch plans", "email", course=None, term=None,
                          texts=("Pizza on Friday?",)),
    }


def test_interview_pack_groups_cv_and_no_web(db: Session, fake_llm: Any) -> None:
    d = _seed(db)
    pack = build_interview_pack(db, "Northwind Analytics", "product analyst")
    keys = [s.key for s in pack.sections]
    assert keys[0] == "my_cv"
    order = ["my_cv", "projects", "about_company", "past_notes", "talking_points"]
    assert keys == [k for k in order if k in keys]  # fixed order, empty groups hidden
    assert not any("web" in s.key or "web" in s.title.lower() for s in pack.sections)
    cv = pack.sections[0].items
    assert len(cv) == 1 and cv[0].id == f"doc_{d['cv_new'].id}"
    fields = {f.label: f.value for f in cv[0].description.fields}
    assert fields["Version"].startswith("Latest of 3") and "CV_v2.pdf" in fields["Other versions"]
    about = next(s for s in pack.sections if s.key == "about_company")
    assert about.title == "About Northwind Analytics in my files"
    assert [i.id for i in about.items] == [f"doc_{d['mail'].id}"]
    past = next(s for s in pack.sections if s.key == "past_notes")
    assert f"doc_{d['notes'].id}" in [i.id for i in past.items]
    all_ids = [i.id for s in pack.sections for i in s.items]
    assert f"doc_{d['unrelated'].id}" not in all_ids
    assert "build_ms" in pack.timing_ms


def test_talking_points_cited_from_groups_only(db: Session, fake_llm: Any) -> None:
    d = _seed(db)
    n, cv, mail = d["notes"].passages, d["cv_new"].passages[0], d["mail"].passages[0]
    fake_llm.push(BulletsOut(bullets=[
        Bullet(text="Pricing project win.", passage_id=cv.ref, quote="improved margins by 3 percentage points"),
        Bullet(text="Shortlisted for round two.", passage_id=mail.ref, quote="has shortlisted you for round two"),
        Bullet(text="Market sizing practice.", passage_id=n[0].ref, quote="size the market for electric scooters"),
        Bullet(text="Invented.", passage_id=n[1].ref, quote="They loved my presentation"),
        Bullet(text="Unrelated doc.", passage_id=d["unrelated"].passages[0].ref, quote="Pizza on Friday?"),
    ]))
    pack = build_interview_pack(db, "Northwind Analytics", "product analyst")
    tp = pack.sections[-1]
    assert tp.key == "talking_points" and len(tp.items) == 3
    assert {"Invented.", "Unrelated doc."}.isdisjoint(i.title for i in tp.items)


def test_interview_cache_and_handler_paths(db: Session, fake_llm: Any) -> None:
    _seed(db)
    first = build_interview_pack(db, "Contoso", "consultant")
    again = build_interview_pack(db, "contoso", "Consultant")
    assert "cache_ms" in again.timing_ms and again.pack_key == first.pack_key

    out = dispatch(HandlerRequest(db=db, text="prep me for Thursday's interview", intent="interview_prep",
                                  entities={}))
    assert isinstance(out, MessageResult) and out.text == "Which company and role?"

    db.add(Item(kind="event", source_type="calendar", source_id="ev1", title="Interview – Fabrikam",
                due_at=datetime.now(UTC) + timedelta(days=3)))
    db.add(Item(kind="event", source_type="calendar", source_id="ev2", title="Team lunch",
                due_at=datetime.now(UTC) + timedelta(days=2)))
    db.flush()
    chips = dispatch(HandlerRequest(db=db, text="prep me for Thursday's interview", intent="interview_prep",
                                    entities={}))
    assert isinstance(chips, ChipsResult) and [c.label for c in chips.chips] == ["Fabrikam"]
    pack = dispatch(HandlerRequest(db=db, text=chips.chips[0].command, intent="interview_prep", entities={}))
    assert isinstance(pack, PackResult) and pack.header.startswith("Interview · Fabrikam")


def test_parse_company_role() -> None:
    assert parse_company_role("prep me for the interview with Acme for product manager") == ("Acme", "product manager")
    assert parse_company_role("interview at Contoso tomorrow")[0] == "Contoso"
    assert parse_company_role("/prep Acme | analyst") == ("Acme", "analyst")
    assert parse_company_role("prep me for Thursday's interview") == (None, None)
    assert company_from_event_title("Interview – Fabrikam (Round 2)") == "Fabrikam"
