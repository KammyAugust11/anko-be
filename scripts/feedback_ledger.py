#!/usr/bin/env python3
"""Feedback intake ledger for Anko BE.

Design adapted from muse-agent-operations-kit §5.12 (MIT) —
https://github.com/Chisiki1/muse-agent-operations-kit — see NOTICE.

Purpose: every correction / pointer received (from the user, self-review,
subordinates, audits) is registered the moment it arrives and stays OPEN
until a disposition is attached. A disposition is only complete with the
3-point set: the name of the judgment point created, where it fires next,
and the next opportunity to measure it. Closing with a spot fix only
additionally requires a recorded reason.

Category split: failure to do what was already decided = defect;
a preference learned only by being told = preference (not counted as a
defect). The same recurrence-key arriving a second time automatically
promotes the item to a case (auto_case: true). The case itself lives in
the daily log's prediction-error entries and the lessons section of your
standing-rules file; this ledger only references it (linked_case) — no
double source of truth.

Items from a designated private source: use --private. That switches the
store to a segregated store under ~/memory/private/ (contents never
enter this main ledger, and are never surfaced to anyone else) and
minimises stdout to id + status only. Keeping one person's corrections
in a store of their own is a deliberate design point, not an afterthought.

Storage: feedback_ledger.jsonl (append-only log; state is rebuilt by replay).
"""
import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

STORE = Path(__file__).with_name("feedback_ledger.jsonl")
PRIVATE_STORE = Path.home() / "memory" / "private" / "segregated-feedback-ledger.jsonl"
JST = timezone(timedelta(hours=9))

store_path = STORE
private_mode = False


def now_iso():
    return datetime.now(JST).isoformat(timespec="seconds")


def load_events():
    if not store_path.exists():
        return []
    events = []
    for line in store_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line))
    return events


def build_state():
    items = {}
    for ev in load_events():
        kind = ev.get("type")
        if kind == "add":
            items[ev["id"]] = {
                "id": ev["id"],
                "ts_received": ev["ts"],
                "source": ev.get("source", ""),
                "summary": ev.get("summary", ""),
                "category": ev.get("category", "defect"),
                "recurrence_key": ev.get("recurrence_key", ""),
                "deadline": ev.get("deadline", ""),
                "closure_evidence": ev.get("closure_evidence", ""),
                "auto_case": bool(ev.get("auto_case", False)),
                "status": "open",
                "disposition": None,
                "transfer_test": "pending",
            }
        elif kind == "dispose" and ev["id"] in items:
            it = items[ev["id"]]
            it["status"] = "disposed"
            it["disposition"] = {
                "kind": ev["kind"],
                "reason": ev.get("reason", ""),
                "judgment_point": ev.get("judgment_point", ""),
                "next_trigger": ev.get("next_trigger", ""),
                "next_measurement": ev.get("next_measurement", ""),
                "linked_case": ev.get("linked_case", ""),
                "ts": ev["ts"],
            }
        elif kind == "transfer" and ev["id"] in items:
            items[ev["id"]]["transfer_test"] = ev["result"]
    return items


def append(ev):
    store_path.parent.mkdir(parents=True, exist_ok=True)
    with store_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def next_id(items):
    return (max(items.keys()) + 1) if items else 1


def fail(msg):
    print(f"STATUS: FAILED\n{msg}", file=sys.stderr)
    sys.exit(1)


def main():
    global store_path, private_mode
    ap = argparse.ArgumentParser(description="Feedback intake ledger (§5.12)")
    ap.add_argument("--store", default="", help="override store path (testing)")
    ap.add_argument("--private", action="store_true",
                    help="private-source segregated store (~/memory/private/), minimal stdout")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--source", required=True,
                       choices=["user", "self", "subordinate", "audit"])
    p_add.add_argument("--summary", required=True)
    p_add.add_argument("--category", default="defect", choices=["defect", "preference"])
    p_add.add_argument("--recurrence-key", default="")
    p_add.add_argument("--deadline", default="")
    p_add.add_argument("--closure-evidence", default="")

    p_list = sub.add_parser("list")
    p_list.add_argument("--all", action="store_true", help="include disposed items")

    p_dis = sub.add_parser("dispose")
    p_dis.add_argument("--id", type=int, required=True)
    p_dis.add_argument("--kind", required=True,
                       choices=["case", "rule", "spot-fix", "preference"])
    p_dis.add_argument("--reason", default="")
    p_dis.add_argument("--judgment-point", default="")
    p_dis.add_argument("--next-trigger", default="")
    p_dis.add_argument("--next-measurement", default="")
    p_dis.add_argument("--linked-case", default="")

    p_tr = sub.add_parser("transfer")
    p_tr.add_argument("--id", type=int, required=True)
    p_tr.add_argument("--result", required=True, choices=["used", "not-used"])

    args = ap.parse_args()
    private_mode = args.private
    if args.store:
        store_path = Path(args.store)
    elif private_mode:
        store_path = PRIVATE_STORE

    items = build_state()

    if args.cmd == "add":
        auto_case = False
        if args.recurrence_key:
            prior = [i for i in items.values()
                     if i["recurrence_key"] == args.recurrence_key]
            auto_case = len(prior) >= 1
        iid = next_id(items)
        append({"type": "add", "id": iid, "source": args.source,
                "summary": args.summary, "category": args.category,
                "recurrence_key": args.recurrence_key, "deadline": args.deadline,
                "closure_evidence": args.closure_evidence,
                "auto_case": auto_case, "ts": now_iso()})
        if private_mode:
            print(f"STATUS: OK\n#{iid} [open]")
        else:
            note = " (auto_case: same recurrence-key seen before)" if auto_case else ""
            print(f"STATUS: OK\nregistered feedback #{iid} [{args.category}]{note}")
    elif args.cmd == "list":
        shown = [i for i in sorted(items.values(), key=lambda x: x["id"])
                 if args.all or i["status"] == "open"]
        if private_mode:
            print("STATUS: OK")
            if not shown:
                print("(none)")
            for i in shown:
                print(f"#{i['id']} [{i['status']}]")
            return
        print("STATUS: OK")
        if not shown:
            print("(no open feedback)" if not args.all else "(no feedback registered)")
        for i in shown:
            line = f"#{i['id']} [{i['status']}] ({i['source']}/{i['category']}) {i['summary']}"
            if i["auto_case"]:
                line += " [auto_case]"
            print(line)
            if i["recurrence_key"]:
                print(f"    recurrence-key: {i['recurrence_key']}")
            if i["deadline"]:
                print(f"    deadline: {i['deadline']}")
            if i["disposition"]:
                d = i["disposition"]
                print(f"    disposition: {d['kind']}"
                      + (f" — {d['reason']}" if d["reason"] else ""))
                if d["judgment_point"]:
                    print(f"    judgment point: {d['judgment_point']} / fires: "
                          f"{d['next_trigger']} / measure: {d['next_measurement']}")
                if d["linked_case"]:
                    print(f"    linked case: {d['linked_case']}")
            print(f"    transfer test: {i['transfer_test']}")
    elif args.cmd == "dispose":
        it = items.get(args.id)
        if not it:
            fail(f"no feedback #{args.id}")
        if it["status"] != "open":
            fail(f"feedback #{args.id} is already disposed")
        if args.kind == "spot-fix" and not args.reason:
            fail("dispose --kind spot-fix requires --reason")
        if args.kind != "preference":
            missing = [name for name, val in [
                ("--judgment-point", args.judgment_point),
                ("--next-trigger", args.next_trigger),
                ("--next-measurement", args.next_measurement)] if not val]
            if missing:
                fail("dispose requires the 3-point set (missing: "
                     + ", ".join(missing) + "); only --kind preference is exempt")
        append({"type": "dispose", "id": args.id, "kind": args.kind,
                "reason": args.reason, "judgment_point": args.judgment_point,
                "next_trigger": args.next_trigger,
                "next_measurement": args.next_measurement,
                "linked_case": args.linked_case, "ts": now_iso()})
        if private_mode:
            print(f"STATUS: OK\n#{args.id} [disposed]")
        else:
            print(f"STATUS: OK\nfeedback #{args.id} disposed as {args.kind}")
    elif args.cmd == "transfer":
        it = items.get(args.id)
        if not it:
            fail(f"no feedback #{args.id}")
        append({"type": "transfer", "id": args.id, "result": args.result,
                "ts": now_iso()})
        if private_mode:
            print(f"STATUS: OK\n#{args.id} [{it['status']}]")
        else:
            print(f"STATUS: OK\nfeedback #{args.id} transfer test: {args.result}")


if __name__ == "__main__":
    main()
