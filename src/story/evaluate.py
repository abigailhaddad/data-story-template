"""Run Claude over the named test sets and report what it got right.

    story-eval --out out        # needs ANTHROPIC_API_KEY; small, capped spend (see --cap)

Recall: every item in tests/fixtures/recall.json should come back included with a checked sentence.
Precision: every "model" item in tests/fixtures/negatives.json should come back include=false.
Writes out/eval.json and prints one line per item. Exits 1 if any recall item or negative goes the wrong way, so
the eval workflow shows red.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import llm, run, screen
from .config import load

FIX = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def judge_all(recall: list[dict], negatives: list[dict], c: dict, ledger) -> list[dict]:
    rows = []
    for kind, items in (("recall", recall), ("negative", negatives)):
        for it in items:
            rec = run.judge(it, screen.screen(it), "main", c, True, ledger)
            p = rec.get("pick") or {}
            kept = bool(p.get("include")) and p.get("source") == "claude"
            rows.append({"set": kind, "id": it["id"], "kept": kept, "centrality": p.get("centrality"),
                         "why": p.get("why"), "problems": p.get("problems"),
                         "ok": kept if kind == "recall" else not kept})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="story-eval")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--cap", type=float, default=0.5)
    a = ap.parse_args(argv)
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        print("story-eval needs ANTHROPIC_API_KEY", file=sys.stderr)
        return 2
    c = load()
    recall = json.loads((FIX / "recall.json").read_text())["items"]
    negatives = json.loads((FIX / "negatives.json").read_text())["model"]
    ledger = llm.Ledger(a.cap)
    try:
        rows = judge_all(recall, negatives, c, ledger)
    except llm.CapReached as exc:
        print(f"::error::Eval stopped: {exc}. Nothing was scored; raise --cap if the sets grew.", file=sys.stderr)
        return 1
    summary = {"recall": f"{sum(r['ok'] for r in rows if r['set'] == 'recall')}/{len(recall)}",
               "negatives_rejected": f"{sum(r['ok'] for r in rows if r['set'] == 'negative')}/{len(negatives)}",
               "wrong": [r["id"] for r in rows if not r["ok"]], "cost": ledger.summary()}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "eval.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    for r in rows:
        print(f"{'ok ' if r['ok'] else 'BAD'} {r['set']:8s} {r['id']:14s} kept={r['kept']!s:5s} {r['why'] or ''}")
    print(json.dumps(summary, indent=1))
    return 0 if not summary["wrong"] else 1


if __name__ == "__main__":
    sys.exit(main())
