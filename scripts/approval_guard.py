#!/usr/bin/env python3
"""Approval value lock (TOCTOU guard).

One of the core principles of Anko BE (see docs/principles.md) is that
approval binds to the concrete values at execution time, not to the
plan text. This tool mechanises it:

  register: when the user approves an action, store sha256 of its exact
            values (recipient, amount, message text, ...) in a ledger.
  verify:   right before executing, recompute the hash of the values
            about to be used. OK = identical to what was approved.
            MISMATCH = something changed after approval: stop and
            re-confirm with the user. Never execute on a mismatch.
  consume:  after a successful execution, drop the entry (one-shot).

Ledger: approval_ledger.json next to this script ({version, payload},
hash-checked writes, same convention as the other BE scripts).

Usage:
  approval_guard.py register --id ID --values-json '{"to":"...","amount":100}'
  approval_guard.py register --id ID --text-file draft.txt
  approval_guard.py verify   --id ID --values-json '{...}'
  approval_guard.py verify   --id ID --text-file draft.txt
  approval_guard.py consume  --id ID
Exit codes: verify -> 0 OK, 2 MISMATCH, 3 unknown id.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

LEDGER = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "approval_ledger.json")


def canonical(args) -> bytes:
    if args.values_json:
        obj = json.loads(args.values_json)
        return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8")
    with open(args.text_file, "rb") as fh:
        return fh.read()


def digest(args) -> str:
    return hashlib.sha256(canonical(args)).hexdigest()


def load_ledger():
    if not os.path.exists(LEDGER):
        return 0, None, {}
    with open(LEDGER, "rb") as fh:
        raw = fh.read()
    h = hashlib.sha256(raw).hexdigest()
    d = json.loads(raw.decode("utf-8"))
    if isinstance(d, dict) and "payload" in d:
        return int(d.get("version", 0)), h, d["payload"]
    return 0, h, d


def save_ledger(version, hash_at_load, payload):
    if os.path.exists(LEDGER):
        with open(LEDGER, "rb") as fh:
            now = hashlib.sha256(fh.read()).hexdigest()
        if hash_at_load is not None and now != hash_at_load:
            print("LEDGER: conflict (changed since load; not overwritten)")
            sys.exit(4)
    with open(LEDGER, "w", encoding="utf-8") as fh:
        json.dump({"version": version + 1, "payload": payload}, fh,
                  ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["register", "verify", "consume"])
    ap.add_argument("--id", required=True)
    ap.add_argument("--values-json")
    ap.add_argument("--text-file")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    version, h, payload = load_ledger()

    if args.cmd == "register":
        if not (args.values_json or args.text_file):
            ap.error("register needs --values-json or --text-file")
        payload[args.id] = {
            "sha256": digest(args),
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "note": args.note,
        }
        save_ledger(version, h, payload)
        print(f"REGISTERED: {args.id} sha256={payload[args.id]['sha256'][:16]}...")
        return 0

    if args.cmd == "verify":
        entry = payload.get(args.id)
        if entry is None:
            print(f"VERIFY: UNKNOWN_ID ({args.id})")
            return 3
        now = digest(args)
        if now == entry["sha256"]:
            print(f"VERIFY: OK ({args.id})")
            return 0
        print(f"VERIFY: MISMATCH ({args.id}) approved={entry['sha256'][:16]}... "
              f"current={now[:16]}... — stop and re-confirm")
        return 2

    if args.cmd == "consume":
        if args.id in payload:
            del payload[args.id]
            save_ledger(version, h, payload)
            print(f"CONSUMED: {args.id}")
        else:
            print(f"CONSUME: not found ({args.id})")
        return 0


if __name__ == "__main__":
    sys.exit(main())
