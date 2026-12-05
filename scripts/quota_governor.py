#!/usr/bin/env python3
"""Quota governor for Anko BE (DVFS analogue).

The agent's periodic usage allowance is the scarcest resource in the
engine. This tool records the last checked usage percentage and reports
the operating mode the agent should be in. It does not throttle
conversation — only backstage work (subordinate consults, heavy
background jobs).

Modes:
  NORMAL   (<70%)  business as usual
  ECONOMY  (70-85%) defer non-urgent subordinate consults; script-first
                    for checks; postpone heavy digests
  CRITICAL (>85%)  subordinate consults only for urgent user-facing work;
                   heavy jobs deferred — except a deliberate pre-reset
                   burn (a heavy digest run just before the allowance
                   resets, on purpose)

Usage:
  quota_governor.py set --pct 67 [--note "..."]
  quota_governor.py mode
State: quota_governor_state.json next to this script ({version, payload},
hash-checked writes, same convention as the other BE scripts).
The percentage only changes when the agent checks its usage status;
a stale reading is shown with its timestamp so it is never mistaken
for a live value.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "quota_governor_state.json")


def mode_for(pct):
    if pct > 85:
        return "CRITICAL"
    if pct >= 70:
        return "ECONOMY"
    return "NORMAL"


def load():
    if not os.path.exists(STATE):
        return 0, None, {}
    with open(STATE, "rb") as fh:
        raw = fh.read()
    h = hashlib.sha256(raw).hexdigest()
    d = json.loads(raw.decode("utf-8"))
    if isinstance(d, dict) and "payload" in d:
        return int(d.get("version", 0)), h, d["payload"]
    return 0, h, d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["set", "mode"])
    ap.add_argument("--pct", type=float)
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    version, h, payload = load()
    if args.cmd == "set":
        if args.pct is None:
            ap.error("set needs --pct")
        payload = {"pct": args.pct, "mode": mode_for(args.pct),
                   "checked_at": datetime.now(timezone.utc).isoformat(),
                   "note": args.note}
        if os.path.exists(STATE):
            with open(STATE, "rb") as fh:
                if hashlib.sha256(fh.read()).hexdigest() != h:
                    print("STATE: conflict (not overwritten)")
                    return 4
        with open(STATE, "w", encoding="utf-8") as fh:
            json.dump({"version": version + 1, "payload": payload}, fh,
                      ensure_ascii=False, indent=1)
        print(f"SET: {args.pct}% -> mode {payload['mode']}")
        return 0

    if not payload:
        print("MODE: UNKNOWN (no reading recorded)")
        return 0
    print(f"MODE: {payload['mode']} (usage {payload['pct']}%, "
          f"checked {payload['checked_at']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
