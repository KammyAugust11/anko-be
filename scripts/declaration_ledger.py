#!/usr/bin/env python3
"""Declaration ledger for Anko BE.

Design adapted from muse-agent-operations-kit §5.11 (MIT) —
https://github.com/Chisiki1/muse-agent-operations-kit — see NOTICE.

Purpose: a declaration that implies a write to a real file ("written",
"recorded", "updated") is registered the moment it is made, and the row
closes ONLY when both the write and a read-back verification have
happened. Saying it is not evidence of having done it. A closed row
whose write can no longer be found in the target file is returned to
unreflected (reopened) by `recheck`.

Scope: declarations made to the user plus declarations about writes to
standing files (your standing-rules file, memory file, goal records,
standing scripts/config). Casual chat statements are out of scope.

State machine: open -> written_unverified -> closed (on successful
verify). reopened is treated the same as open.

Storage: declaration_ledger.jsonl (append-only log; state rebuilt by replay).
"""
import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

STORE = Path(__file__).with_name("declaration_ledger.jsonl")
JST = timezone(timedelta(hours=9))
STALE_AFTER = timedelta(hours=24)

store_path = STORE


def now():
    return datetime.now(JST)


def now_iso():
    return now().isoformat(timespec="seconds")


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
                "statement": ev.get("statement", ""),
                "target_file": ev.get("target_file", ""),
                "target_anchor": ev.get("target_anchor", ""),
                "context": ev.get("context", ""),
                "status": "open",
                "ts_declared": ev["ts"],
                "written_ts": "",
                "verified_ts": "",
            }
        elif kind == "written" and ev["id"] in items:
            it = items[ev["id"]]
            if it["status"] in ("open", "reopened"):
                it["status"] = "written_unverified"
                it["written_ts"] = ev["ts"]
        elif kind == "verify" and ev["id"] in items:
            it = items[ev["id"]]
            it["status"] = "closed"
            it["verified_ts"] = ev["ts"]
        elif kind == "reopen" and ev["id"] in items:
            it = items[ev["id"]]
            it["status"] = "reopened"
            it["verified_ts"] = ""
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


def anchor_found(item):
    """Return (found, error_message). Reads the real target file."""
    path = Path(item["target_file"]).expanduser()
    if not path.exists():
        return False, f"target file not found: {path}"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return False, f"cannot read target file: {e}"
    return item["target_anchor"] in text, ""


def format_item(i):
    return (f"#{i['id']} [{i['status']}] {i['statement']}\n"
            f"    target: {i['target_file']} :: anchor: {i['target_anchor']!r}\n"
            f"    declared: {i['ts_declared']}"
            + (f" / written: {i['written_ts']}" if i["written_ts"] else "")
            + (f" / verified: {i['verified_ts']}" if i["verified_ts"] else ""))


def main():
    global store_path
    ap = argparse.ArgumentParser(description="Declaration ledger (§5.11)")
    ap.add_argument("--store", default="", help="override store path (testing)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--statement", required=True)
    p_add.add_argument("--target-file", required=True)
    p_add.add_argument("--target-anchor", required=True,
                       help="string that must exist in the target file after the write")
    p_add.add_argument("--context", default="")

    p_written = sub.add_parser("written")
    p_written.add_argument("--id", type=int, required=True)

    p_verify = sub.add_parser("verify")
    p_verify.add_argument("--id", type=int, required=True)

    p_list = sub.add_parser("list")
    p_list.add_argument("--stale", action="store_true",
                        help="only open/written_unverified/reopened rows older than 24h")

    sub.add_parser("recheck")

    args = ap.parse_args()
    if args.store:
        store_path = Path(args.store)

    items = build_state()

    if args.cmd == "add":
        iid = next_id(items)
        append({"type": "add", "id": iid, "statement": args.statement,
                "target_file": args.target_file,
                "target_anchor": args.target_anchor,
                "context": args.context, "ts": now_iso()})
        print(f"STATUS: OK\nregistered declaration #{iid} [open]")
    elif args.cmd == "written":
        it = items.get(args.id)
        if not it:
            fail(f"no declaration #{args.id}")
        if it["status"] == "closed":
            fail(f"declaration #{args.id} is already closed")
        append({"type": "written", "id": args.id, "ts": now_iso()})
        print(f"STATUS: OK\ndeclaration #{args.id} marked written (unverified)")
    elif args.cmd == "verify":
        it = items.get(args.id)
        if not it:
            fail(f"no declaration #{args.id}")
        if it["status"] == "closed":
            fail(f"declaration #{args.id} is already closed")
        found, err = anchor_found(it)
        if not found:
            fail(f"declaration #{args.id} NOT verified: "
                 + (err or f"anchor {it['target_anchor']!r} not found in "
                           f"{it['target_file']} — row stays {it['status']}"))
        append({"type": "verify", "id": args.id, "verify_method": "read",
                "ts": now_iso()})
        print(f"STATUS: OK\ndeclaration #{args.id} verified by read-back, closed")
    elif args.cmd == "list":
        shown = sorted(items.values(), key=lambda x: x["id"])
        if args.stale:
            cutoff = now() - STALE_AFTER
            shown = [i for i in shown
                     if i["status"] in ("open", "written_unverified", "reopened")
                     and datetime.fromisoformat(i["ts_declared"]) < cutoff]
        print("STATUS: OK")
        if not shown:
            print("(no stale declarations)" if args.stale
                  else "(no declarations registered)")
        for i in shown:
            print(format_item(i))
    elif args.cmd == "recheck":
        closed = [i for i in sorted(items.values(), key=lambda x: x["id"])
                  if i["status"] == "closed"]
        reopened = []
        for it in closed:
            found, _err = anchor_found(it)
            if not found:
                append({"type": "reopen", "id": it["id"], "ts": now_iso()})
                reopened.append(it["id"])
        print(f"STATUS: OK\nrechecked {len(closed)} closed row(s); "
              f"reopened: {reopened if reopened else 'none'}")


if __name__ == "__main__":
    main()
