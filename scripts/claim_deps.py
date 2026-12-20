#!/usr/bin/env python3
"""Lightweight dependency memo for important claims.

Purpose: when an important claim is corrected, find what depends on it so the
dependents get flagged for re-check instead of silently keeping the old value.

Rules:
- Dependencies are one-directional: claim -> dependents.
- Traversal depth is at most 2.
- A correction flags dependents as "needs re-check"; it never auto-invalidates them.
- Periodic cleanup: entries whose re-check is done and that nothing
  references any more can be pruned in a regular review.

Storage: claim_deps.jsonl (append-only log; state is rebuilt by replay).
"""
import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

STORE = Path(__file__).with_name("claim_deps.jsonl")


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_events():
    if not STORE.exists():
        return []
    events = []
    for line in STORE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return events


def build_state():
    claims = {}
    for ev in load_events():
        kind = ev.get("type")
        if kind == "add":
            claims[ev["id"]] = {
                "id": ev["id"],
                "claim": ev["claim"],
                "source": ev.get("source", ""),
                "dependents": ev.get("dependents", []),
                "confidence": ev.get("confidence", "未確認"),
                "review_by": ev.get("review_by", ""),
                "status": "active",
                "added": ev["ts"],
                "history": [],
            }
        elif kind == "correct" and ev["id"] in claims:
            c = claims[ev["id"]]
            c["claim"] = ev["new_claim"]
            c["status"] = "needs_recheck"
            c["history"].append({"ts": ev["ts"], "old": ev.get("old_claim", ""), "new": ev["new_claim"]})
        elif kind == "recheck_done" and ev["id"] in claims:
            claims[ev["id"]]["status"] = "active"
            claims[ev["id"]]["history"].append({"ts": ev["ts"], "recheck_done": ev.get("note", "")})
        elif kind == "retire" and ev["id"] in claims:
            claims[ev["id"]]["status"] = "retired"
    return claims


def append(ev):
    with STORE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def next_id(claims):
    return (max(claims.keys()) + 1) if claims else 1


def dependents_within_depth(claims, start_id, max_depth=2):
    """Return [(depth, dependent_label)] walking claim->dependent-claim links.

    A dependent label that exactly matches another claim's text is followed
    one more level, up to max_depth. Plain labels are leaves.
    """
    by_text = {c["claim"]: c for c in claims.values() if c["status"] != "retired"}
    out = []
    frontier = [(start_id, 0)]
    seen = set()
    while frontier:
        cid, depth = frontier.pop(0)
        if cid in seen or depth >= max_depth:
            continue
        seen.add(cid)
        c = claims.get(cid)
        if not c:
            continue
        for dep in c["dependents"]:
            out.append((depth + 1, dep))
            target = by_text.get(dep)
            if target and target["id"] not in seen:
                frontier.append((target["id"], depth + 1))
    return out


def main():
    ap = argparse.ArgumentParser(description="Important-claim dependency memo")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--claim", required=True)
    p_add.add_argument("--source", default="")
    p_add.add_argument("--dependents", default="", help="semicolon-separated labels (files, notes, other claims)")
    p_add.add_argument("--confidence", default="未確認", choices=["確か","だいたい","未確認"])
    p_add.add_argument("--review-by", default="", help="見直し目安 (not a deletion deadline)")

    sub.add_parser("list")

    p_corr = sub.add_parser("correct")
    p_corr.add_argument("--id", type=int, required=True)
    p_corr.add_argument("--new-claim", required=True)

    p_done = sub.add_parser("recheck-done")
    p_done.add_argument("--id", type=int, required=True)
    p_done.add_argument("--note", default="")

    p_ret = sub.add_parser("retire")
    p_ret.add_argument("--id", type=int, required=True)

    args = ap.parse_args()
    claims = build_state()

    if args.cmd == "add":
        cid = next_id(claims)
        deps = [d.strip() for d in args.dependents.split(";") if d.strip()]
        append({"type": "add", "id": cid, "claim": args.claim, "source": args.source,
                "dependents": deps, "confidence": args.confidence, "review_by": args.review_by, "ts": now_iso()})
        print(f"STATUS: OK\nregistered claim #{cid} with {len(deps)} dependent(s)")
    elif args.cmd == "list":
        if not claims:
            print("STATUS: OK\n(no claims registered)")
            return
        print("STATUS: OK")
        for c in sorted(claims.values(), key=lambda x: x["id"]):
            print(f"#{c['id']} [{c['status']}] ({c.get('confidence','未確認')}" + (f", 見直し目安 {c['review_by']}" if c.get("review_by") else "") + f") {c['claim']}")
            if c["source"]:
                print(f"    source: {c['source']}")
            for d in c["dependents"]:
                print(f"    -> {d}")
    elif args.cmd == "correct":
        c = claims.get(args.id)
        if not c:
            print(f"STATUS: FAILED\nno claim #{args.id}", file=sys.stderr)
            sys.exit(1)
        append({"type": "correct", "id": args.id, "old_claim": c["claim"],
                "new_claim": args.new_claim, "ts": now_iso()})
        claims = build_state()
        deps = dependents_within_depth(claims, args.id)
        print(f"STATUS: OK\nclaim #{args.id} corrected; flagged needs_recheck")
        if deps:
            print("dependents to re-check (depth<=2):")
            for depth, label in deps:
                print(f"  [d{depth}] {label}")
        else:
            print("no dependents registered")
    elif args.cmd == "recheck-done":
        if args.id not in claims:
            print(f"STATUS: FAILED\nno claim #{args.id}", file=sys.stderr)
            sys.exit(1)
        append({"type": "recheck_done", "id": args.id, "note": args.note, "ts": now_iso()})
        print(f"STATUS: OK\nclaim #{args.id} re-check done, back to active")
    elif args.cmd == "retire":
        if args.id not in claims:
            print(f"STATUS: FAILED\nno claim #{args.id}", file=sys.stderr)
            sys.exit(1)
        append({"type": "retire", "id": args.id, "ts": now_iso()})
        print(f"STATUS: OK\nclaim #{args.id} retired")


if __name__ == "__main__":
    main()
