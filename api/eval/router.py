"""Router eval: python -m api.eval.router [--cases path]

Runs every case in router_cases.yaml (plus `shashank_messages`) through the real classifier and
prints message / expected / got / pass, accuracy, the trap-set score and the median latency.
Gate (exit code 1 if it fails): at least 9/10 of the "trap" set (scaled: 90%) AND every "clear" case.
Messages are command-box text, not personal data, so they may go to the configured LLM.
"""

from __future__ import annotations

import argparse
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import yaml

from api.router import RouterResult, classify

DEFAULT_CASES = Path(__file__).with_name("router_cases.yaml")


def load_cases(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cases = list(data.get("cases") or []) + list(data.get("shashank_messages") or [])
    for c in cases:
        c.setdefault("ambiguous", False)
        c.setdefault("alternatives", [])
        c.setdefault("set", "clear")
    return cases


def passes(case: dict[str, Any], got: RouterResult) -> bool:
    if got.intent != case["expected"] or got.ambiguous != bool(case["ambiguous"]):
        return False
    return all(a in got.alternatives for a in case["alternatives"])


def gate(results: list[tuple[dict[str, Any], bool]]) -> tuple[bool, int, int, int, int]:
    trap = [ok for c, ok in results if c["set"] == "trap"]
    clear = [ok for c, ok in results if c["set"] != "trap"]
    need = math.ceil(len(trap) * 0.9)
    ok = sum(trap) >= need and all(clear)
    return ok, sum(trap), len(trap), sum(clear), len(clear)


def _fmt_got(r: RouterResult) -> str:
    return r.intent + (f" (ambiguous: {', '.join(r.alternatives)})" if r.ambiguous else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    args = ap.parse_args(argv)
    cases = load_cases(args.cases)
    results: list[tuple[dict[str, Any], bool]] = []
    latencies: list[float] = []
    rows = []
    for c in cases:
        started = time.monotonic()
        got = classify(c["message"])
        latencies.append((time.monotonic() - started) * 1000)
        ok = passes(c, got)
        results.append((c, ok))
        exp = c["expected"] + (f" (ambiguous: {', '.join(c['alternatives'])})" if c["ambiguous"] else "")
        rows.append((c["message"], exp, _fmt_got(got), "pass" if ok else "FAIL", c["set"]))

    w = [max(len(str(r[i])) for r in rows + [("message", "expected", "got", "pass", "set")]) for i in range(5)]
    w[0] = min(w[0], 60)
    print(" | ".join(h.ljust(w[i]) for i, h in enumerate(("message", "expected", "got", "pass", "set"))))
    print("-+-".join("-" * x for x in w))
    for r in rows:
        msg = r[0] if len(r[0]) <= 60 else r[0][:57] + "..."
        print(" | ".join(str(v).ljust(w[i]) for i, v in enumerate((msg, *r[1:]))))
    total_ok = sum(ok for _, ok in results)
    ok, t_ok, t_n, c_ok, c_n = gate(results)
    print()
    print(f"accuracy: {total_ok}/{len(results)} ({100 * total_ok / max(len(results), 1):.0f}%)")
    print(f"trap set: {t_ok}/{t_n} (need {math.ceil(t_n * 0.9)})   clear set: {c_ok}/{c_n} (need all)")
    print(f"median latency: {statistics.median(latencies):.0f} ms" if latencies else "median latency: n/a")
    print(f"gate: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
