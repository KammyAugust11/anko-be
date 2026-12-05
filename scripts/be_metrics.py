#!/usr/bin/env python3
"""Anko BE quality metrics ledger.

One JSONL line per subordinate task, recorded by the integrating agent
(the PPE) at integration time: who did it, how many tokens it cost
(when known), and the integrator's verdict. This is the ground truth
for "does BE improve quality?" — subordinate self-reported numbers are
never entered here; verdicts are the integrator's alone.

Usage:
  be_metrics.py log --worker reviewer --task quality-review --verdict adopted
                    [--tokens 542] [--note "..."]
  be_metrics.py summary
Verdicts: adopted | adopted_with_edits | rejected
Ledger: be_metrics.jsonl next to this script (append-only)
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

LEDGER = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "be_metrics.jsonl")
VERDICTS = ["adopted", "adopted_with_edits", "rejected"]


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("log")
    lg.add_argument("--worker", required=True)
    lg.add_argument("--task", required=True)
    lg.add_argument("--verdict", required=True, choices=VERDICTS)
    lg.add_argument("--tokens", type=int, default=None)
    lg.add_argument("--note", default="")
    sub.add_parser("summary")
    args = ap.parse_args()

    if args.cmd == "log":
        rec = {"ts": datetime.now(timezone.utc).isoformat(),
               "worker": args.worker, "task": args.task,
               "verdict": args.verdict, "tokens": args.tokens,
               "note": args.note}
        with open(LEDGER, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print("LOGGED:", json.dumps(rec, ensure_ascii=False))
        return 0

    rows = []
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8") as fh:
            rows = [json.loads(ln) for ln in fh if ln.strip()]
    by_worker = {}
    for r in rows:
        w = by_worker.setdefault(r["worker"], {v: 0 for v in VERDICTS} | {"tokens": 0, "n": 0})
        w[r["verdict"]] += 1
        w["n"] += 1
        w["tokens"] += r.get("tokens") or 0
    print(f"total tasks: {len(rows)}")
    for worker, w in sorted(by_worker.items()):
        clean = w["adopted"] / w["n"] * 100 if w["n"] else 0
        print(f"- {worker}: n={w['n']} adopted={w['adopted']} "
              f"with_edits={w['adopted_with_edits']} rejected={w['rejected']} "
              f"clean_rate={clean:.0f}% tokens={w['tokens']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
