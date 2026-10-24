"""FIND eval: python -m api.eval.find

Seeds the fictional FIND fixtures into the development database (if missing), runs every case in
api/eval/find_cases.yaml through the real ask_docs flow (live LLM when LLM_PROVIDER=gemini; fixture
text only, so the free-tier key is allowed), prints a pass/fail table and the Case 4 gate (all
answers correct with the expected document + location AND all refusals exact), then times 10
find_file lookups end to end. Exit code 0 only when the gate passes.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import yaml

from api.config import REFUSAL, get_settings
from api.db import session_scope
from api.schemas import AnswerResult, RefusalResult

CASES = Path(__file__).with_name("find_cases.yaml")
SPEED_QUERIES = ["CV", "case brief", "ratios", "working capital", "placement cell", "DCF meeting",
                 "Shashank_CV_v2", "FSA", "discount rate", "submission rules"]


def run_case(db: Any, case: dict[str, Any]) -> tuple[bool, str]:
    from api.find.answer import answer_question

    res = answer_question(db, case["question"])
    if case["expect"] == "refusal":
        ok = isinstance(res, RefusalResult) and res.text == REFUSAL
        return ok, "refused" if ok else f"{res.type}: {getattr(res, 'item', None) and res.item.title}"  # type: ignore[union-attr]
    if not isinstance(res, AnswerResult):
        return False, f"{res.type}"
    hit = any(q.doc_title == case["document"] and q.location == case["location"] for q in res.item.description.quotes)
    cites = "; ".join(f"{q.doc_title} @ {q.location}" for q in res.item.description.quotes)
    return hit, f"{res.item.title} [{cites}]"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows console default (cp1252) can't print "−" / "›"
    s = get_settings()
    if not s.is_dev:
        print("Run the FIND eval only with APP_ENV=development.")
        return 2
    cases = (yaml.safe_load(CASES.read_text(encoding="utf-8")) or {}).get("fixture_cases", [])
    with session_scope() as db:
        from api.dev.fixtures_find import seed
        from api.find import bm25

        seed(db)
        db.flush()
        bm25.rebuild(db)
    print(f"LLM provider: {s.llm_provider} · models fast={s.llm_model_fast} smart={s.llm_model_smart}")
    rows: list[tuple[str, str, bool, str]] = []
    with session_scope() as db:
        for c in cases:
            ok, detail = run_case(db, c)
            rows.append((c["expect"], c["question"], ok, detail))
    print("\n| # | expect | pass | question | got |\n|---|---|---|---|---|")
    for i, (exp, q, ok, detail) in enumerate(rows, start=1):
        print(f"| {i} | {exp} | {'PASS' if ok else 'FAIL'} | {q} | {detail} |")
    answers = sum(1 for e, _, ok, _ in rows if e == "answer" and ok)
    refusals = sum(1 for e, _, ok, _ in rows if e == "refusal" and ok)
    n_ans = sum(1 for e, *_ in rows if e == "answer")
    n_ref = sum(1 for e, *_ in rows if e == "refusal")
    gate = answers == n_ans and refusals == n_ref and n_ans >= 3 and n_ref >= 3
    print(f"\nOverall: {answers}/{n_ans} cited answers, {refusals}/{n_ref} refusals -> "
          f"{'GATE PASSED' if gate else 'GATE FAILED'}")

    from api.find.service import find_rows

    times: list[int] = []
    with session_scope() as db:
        for q in SPEED_QUERIES:
            t0 = time.perf_counter()
            res = find_rows(db, q)
            times.append(int((time.perf_counter() - t0) * 1000))
            print(f"find_file {q!r}: {len(res.items)} rows, {times[-1]} ms")
    print(f"find_file speed: max {max(times)} ms, avg {sum(times) // len(times)} ms over {len(times)} lookups")
    return 0 if gate else 1


if __name__ == "__main__":
    sys.exit(main())
