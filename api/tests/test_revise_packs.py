"""REVISE course catalogue + packs: fixed group order, alias/fuzzy matching, cited key points, cache, hide."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from api.handlers import HandlerRequest, dispatch
from api.models import Document, Passage
from api.revise import packs
from api.revise.catalogue import match_course, rebuild_from_tags
from api.revise.keypoints import Bullet, BulletsOut
from api.schemas import ChipsResult, PackResult

FSA = "Financial Statement Analysis"


def _doc(db: Session, sid: str, title: str, doc_type: str | None, *, course: str | None = FSA,
         term: str | None = "Term 1", day: int = 1, texts: tuple[str, ...] = ("Some fixture text.",),
         source_type: str = "fixture") -> Document:
    d = Document(source_type=source_type, source_id=sid, title=title, doc_type=doc_type, course=course,
                 term=term, modified_at=datetime(2026, 10, day, 9, 0, tzinfo=UTC), content_hash=f"h-{sid}",
                 tags_locked=True)
    for i, t in enumerate(texts):
        d.passages.append(Passage(location=f"p. {i + 1}", text=t, position=i))
    db.add(d)
    db.flush()
    return d


def _fsa_docs(db: Session) -> dict[str, Document]:
    return {
        "slides": _doc(db, "s6", "Session 6 deck", "slides", day=10),
        "pre2": _doc(db, "pr3", "Week 3 ratio primer", "pre_read", day=3),
        "pre1": _doc(db, "pr2", "Week 2 cash flow reading", "pre_read", day=9),
        "notes": _doc(db, "n4", "Session 4 notes", "session_notes", day=8,
                      texts=("Cash conversion cycle = DIO + DSO - DPO. Working capital matters.",
                             "Inventory days fell from 32 to 29 in FY26.")),
        "meet": _doc(db, "m1", "Group meeting on ratios", "meeting_notes", day=12,
                     texts=("We agreed the current ratio improved to 1.6 in FY26.",)),
        "mail": _doc(db, "e1", "FSA quiz moved", "email", day=13),
        "sheet": _doc(db, "x1", "FSA_Ratios.xlsx", "data_sheet", day=14,
                      texts=("Return on equity rose from 14% to 16%.",)),
        "other_course": _doc(db, "cf1", "Corporate Finance case", "case_brief", course="Corporate Finance"),
    }


def _fsa_id(db: Session) -> int:
    rebuild_from_tags(db)
    m = match_course(db, "FSA")
    assert m.course is not None
    return m.course.id


def test_groups_fixed_order_empty_hidden_and_timing(db: Session, fake_llm: Any) -> None:
    _fsa_docs(db)
    pack = packs.build_course_pack(db, _fsa_id(db))
    assert [s.key for s in pack.sections] == ["pre_reads", "session_notes", "slides", "emails", "other"]
    assert pack.header == "Term 1 · Financial Statement Analysis · 7 items"
    pre = pack.sections[0].items
    assert [i.title for i in pre] == ["Week 2 cash flow reading", "Week 3 ratio primer"]  # week order
    assert pre[0].meta == "Week 2"
    notes = pack.sections[1].items
    assert [i.kind for i in notes] == ["file", "meeting"]  # meeting notes live in Session notes
    assert all(i.dismiss_url and "/api/revise/packs/course:" in i.dismiss_url for s in pack.sections
               for i in s.items)
    assert "build_ms" in pack.timing_ms and "first_row_ms" in pack.timing_ms
    assert all(s.key != "key_points" for s in pack.sections)  # no LLM answer -> no Key points


def test_alias_and_ambiguous_match_shows_chips(db: Session, fake_llm: Any) -> None:
    _doc(db, "a", "x", "slides")
    _doc(db, "b", "y", "slides", course="Marketing Management")
    _doc(db, "c", "z", "slides", course="Marketing Research")
    rebuild_from_tags(db)
    m = match_course(db, "revise term 1 FSA")
    assert m.course is not None and m.course.name == FSA
    assert match_course(db, "financial statement analysis").course is not None
    amb = match_course(db, "marketing")
    assert amb.course is None and len(amb.candidates) == 2
    out = dispatch(HandlerRequest(db=db, text="revise marketing", intent="revise",
                                  entities={"course": "marketing"}))
    assert isinstance(out, ChipsResult) and len(out.chips) == 2
    out2 = dispatch(HandlerRequest(db=db, text="/revise Term 1 FSA", intent="revise",
                                   entities={"course": "Term 1 FSA"}))
    assert isinstance(out2, PackResult) and FSA in out2.header


def _bullets(docs: dict[str, Document], *, valid: int) -> BulletsOut:
    n, m, s = docs["notes"].passages, docs["meet"].passages[0], docs["sheet"].passages[0]
    good = [
        Bullet(text="CCC is DIO plus DSO minus DPO.", passage_id=n[0].ref,
               quote="Cash conversion cycle = DIO + DSO - DPO."),
        Bullet(text="Inventory days fell.", passage_id=n[1].ref, quote="Inventory days fell from 32 to 29"),
        Bullet(text="Current ratio improved.", passage_id=m.ref, quote="the current ratio improved to 1.6"),
        Bullet(text="ROE rose to 16%.", passage_id=s.ref, quote="Return on equity rose from 14% to 16%."),
    ][:valid]
    bad = [
        Bullet(text="Made up claim.", passage_id=n[0].ref, quote="EBITDA margin doubled in FY26"),
        Bullet(text="Unknown passage.", passage_id="p_999999", quote="Working capital matters."),
    ]
    return BulletsOut(bullets=good + bad)


def test_key_points_drop_made_up_and_hide_when_under_three(db: Session, fake_llm: Any) -> None:
    docs = _fsa_docs(db)
    cid = _fsa_id(db)
    fake_llm.push(_bullets(docs, valid=2))
    pack = packs.build_course_pack(db, cid)
    assert all(s.key != "key_points" for s in pack.sections)  # 2 survivors -> hidden

    fake_llm.push(_bullets(docs, valid=4))
    pack = packs.build_course_pack(db, cid, force=True)
    kp = pack.sections[0]
    assert kp.key == "key_points" and kp.collapsed and len(kp.items) == 4
    assert all(i.kind == "keypoint" and len(i.description.quotes) == 1 for i in kp.items)
    assert "Made up claim." not in [i.title for i in kp.items]
    assert fake_llm.calls[-1]["tier"] == "smart" and fake_llm.calls[-1]["personal"] is False


def test_key_points_skipped_for_real_sources_under_fixtures_only(db: Session, fake_llm: Any) -> None:
    _doc(db, "real", "Session 1 notes", "session_notes", source_type="drive")
    pack = packs.build_course_pack(db, _fsa_id(db))
    assert [s.key for s in pack.sections] == ["session_notes"]
    assert fake_llm.calls == []  # PersonalDataBlocked before anything was sent


def test_cache_reused_until_docs_change(db: Session, fake_llm: Any) -> None:
    docs = _fsa_docs(db)
    cid = _fsa_id(db)
    fake_llm.push(_bullets(docs, valid=4))
    first = packs.build_course_pack(db, cid)
    calls = len(fake_llm.calls)
    second = packs.build_course_pack(db, cid)
    assert "cache_ms" in second.timing_ms and len(fake_llm.calls) == calls
    assert [s.key for s in second.sections] == [s.key for s in first.sections]
    docs["slides"].content_hash = "changed"
    db.flush()
    third = packs.build_course_pack(db, cid)
    assert "cache_ms" not in third.timing_ms and len(fake_llm.calls) == calls + 1


def test_pack_hide_unhide_routes(auth_client: Any, db: Session, fake_llm: Any) -> None:
    docs = _fsa_docs(db)
    cid = _fsa_id(db)
    db.commit()
    key = f"course:{cid}"
    did = docs["slides"].id
    assert did in packs.pack_document_ids(db, key)
    r = auth_client.post(f"/api/revise/packs/{key}/hide/{did}")
    assert r.status_code == 200
    pack = auth_client.get(f"/api/revise/packs/course/{cid}").json()
    ids = [i["id"] for s in pack["sections"] for i in s["items"]]
    assert f"doc_{did}" not in ids and pack["header"].endswith("6 items")
    db.expire_all()
    assert did not in packs.pack_document_ids(db, key)
    assert auth_client.post(f"/api/revise/packs/{key}/unhide/{did}").status_code == 200
    pack = auth_client.get(f"/api/revise/packs/course/{cid}").json()
    assert f"doc_{did}" in [i["id"] for s in pack["sections"] for i in s["items"]]
    cat = auth_client.get("/api/revise/catalogue").json()
    names = [c["name"] for t in cat["terms"] for c in t["courses"]]
    assert FSA in names and "Corporate Finance" in names


def test_course_settings_rename_alias_merge(auth_client: Any, db: Session) -> None:
    _doc(db, "a", "Session 1", "slides")
    _doc(db, "b", "Session 2", "slides", course="Fin Stmt Analysis")
    db.commit()
    courses = auth_client.get("/api/revise/courses").json()
    by_name = {c["name"]: c["id"] for c in courses}
    r = auth_client.patch(f"/api/revise/courses/{by_name['Fin Stmt Analysis']}",
                          json={"merge_into_id": by_name[FSA]})
    assert r.status_code == 200
    pack = auth_client.get(f"/api/revise/packs/course/{by_name[FSA]}").json()
    assert pack["header"].endswith("2 items")  # merged course's documents join the pack
    r = auth_client.patch(f"/api/revise/courses/{by_name[FSA]}", json={"name": "FSA (Term 1)", "add_alias": "Accounts"})
    body = r.json()
    assert body["name"] == "FSA (Term 1)" and FSA in body["aliases"] and "Accounts" in body["aliases"]
    pack = auth_client.get(f"/api/revise/packs/course/{by_name[FSA]}").json()
    assert pack["header"].endswith("2 items")  # old name kept as an alias, so tags still match


def test_demo_path_with_dev_fixtures(db: Session, fake_llm: Any) -> None:
    from api.dev import fixtures_find, fixtures_revise

    fixtures_find.seed(db)
    fixtures_revise.seed(db)
    out = dispatch(HandlerRequest(db=db, text="revise term 1 FSA", intent="revise",
                                  entities={"course": "FSA", "term": "term 1"}))
    assert isinstance(out, PackResult) and out.header.startswith("Term 1 · Financial Statement Analysis")
    assert out.sections and all(s.items for s in out.sections)
    prep = dispatch(HandlerRequest(db=db, text="prep me for the interview with Northwind for analyst",
                                   intent="interview_prep", entities={}))
    assert isinstance(prep, PackResult) and prep.sections[0].key == "my_cv"
    assert prep.sections[0].items[0].title.startswith("Shashank_CV_v3")
