#!/usr/bin/env python3
"""Decision queue for Anko BE (decision batching).

The user's attention is a scarce resource and interruptions are
expensive. Non-urgent decisions arising from background work are
queued here instead of interrupting, and are presented as one batch
in a periodic briefing ("decisions waiting"). Urgent items
(time-sensitive, safety, outgoing money) never queue — they are
raised immediately as before.

Usage:
  decision_queue.py add --title "..." [--detail "..."] [--source cron-name]
  decision_queue.py list          # pending items, oldest first
  decision_queue.py resolve --id N  # after the user decides
State: decision_queue_state.json next to this script ({version, payload},
hash-checked writes, same convention as the other BE scripts).
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "decision_queue_state.json")


def load():
    if not os.path.exists(STATE):
        return 0, None, {"next_id": 1, "items": []}
    with open(STATE, "rb") as fh:
        raw = fh.read()
    h = hashlib.sha256(raw).hexdigest()
    d = json.loads(raw.decode("utf-8"))
    if isinstance(d, dict) and "payload" in d:
        return int(d.get("version", 0)), h, d["payload"]
    return 0, h, d


def save(version, h, payload):
    if os.path.exists(STATE) and h is not None:
        with open(STATE, "rb") as fh:
            if hashlib.sha256(fh.read()).hexdigest() != h:
                print("STATE: conflict (not overwritten)")
                sys.exit(4)
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump({"version": version + 1, "payload": payload}, fh,
                  ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["add", "list", "resolve"])
    ap.add_argument("--title")
    ap.add_argument("--detail", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--id", type=int)
    args = ap.parse_args()

    version, h, payload = load()
    items = payload.setdefault("items", [])

    if args.cmd == "add":
        if not args.title:
            ap.error("add needs --title")
        item = {"id": payload["next_id"], "title": args.title,
                "detail": args.detail, "source": args.source,
                "queued_at": datetime.now(timezone.utc).isoformat()}
        payload["next_id"] += 1
        items.append(item)
        save(version, h, payload)
        print(f"QUEUED: #{item['id']} {item['title']}")
        return 0

    if args.cmd == "list":
        if not items:
            print("PENDING: none")
        for it in items:
            print(f"#{it['id']} [{it['source']}] {it['title']}"
                  + (f" — {it['detail']}" if it["detail"] else ""))
        return 0

    if args.id is None:
        ap.error("resolve needs --id")
    before = len(items)
    payload["items"] = [it for it in items if it["id"] != args.id]
    if len(payload["items"]) == before:
        print(f"RESOLVE: #{args.id} not found")
        return 3
    save(version, h, payload)
    print(f"RESOLVED: #{args.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
