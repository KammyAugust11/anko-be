#!/usr/bin/env python3
"""Mechanism effect review for Anko BE.

Design adapted from muse-agent-operations-kit §5.3/§5.9/§7 (MIT) —
https://github.com/Chisiki1/muse-agent-operations-kit — see NOTICE.

Population: scheduled jobs, custom skills, the scripts in this
directory, hooks, and standing rules in your standing-rules file. The
source of truth for where a mechanism lives stays with the existing
side (job definitions, tool ledgers, skill directories, the rules
file); this ledger holds only judgments and never copies content
across (kit §5.9).

REGISTRATION GATE: a mechanism may only be registered with BOTH a
measure method (how and on what occasion its effect will be measured)
and a next review date. A mechanism without a way to be judged is not
added. New mechanisms are registered in the same session that creates
them.

=== The six judgment verbs — CANONICAL DEFINITIONS (kit §5.3) ===
This docstring is the single source of truth for the six verbs; your
standing-rules file carries only a one-line pointer here. Do not
re-define them elsewhere.

  使用 (use)      : keep using it as it is — it works and nothing about
                    it needs to change.
  改良 (improve)  : the trigger is "it is broken / something is
                    missing" — fix it so it works (better).
  強化 (strengthen): the trigger is "it works, so widen its scope or
                    bind it more strongly" — it is effective, therefore
                    extend or tighten it.
  統合 (merge)    : fold it into another mechanism / unify duplicates
                    into one.
  整理 (tidy)     : keep it, but lighten it — lower frequency, shrink
                    scope, reduce the running burden.
  退役 (retire)   : stop it. First candidates are cost class (4)
                    "cost with no value" (§5.3 cost classes: (1) cost
                    directly producing results, (2) cost whose existence
                    itself has value, e.g. a second pair of eyes,
                    (3) cost for safety, (4) cost with no value).

When both 改良 and 強化 seem to apply, name the primary verb and note
the secondary in --note. A judgment is complete only when BOTH harvest
and cost are recorded; one side alone is "judgment incomplete".
Retirement trigger: two consecutive zero-harvest judgments force a
shrink-or-retire judgment on the spot.

Status values: 試行中 (on register) / 使用中 / 改良中 / 統合済み / 退役.
Verb transitions: 使用->使用中, 改良->改良中, 統合->統合済み,
退役->退役. 強化 and 整理 do not change the status value.

Storage: mechanism_review.jsonl (append-only log; state rebuilt by replay).
"""
import argparse
import json
import sys
from datetime import datetime, date, timezone, timedelta
from pathlib import Path

STORE = Path(__file__).with_name("mechanism_review.jsonl")
JST = timezone(timedelta(hours=9))

VERBS = ["使用", "改良", "強化", "統合", "整理", "退役"]
VERB_STATUS = {"使用": "使用中", "改良": "改良中", "統合": "統合済み", "退役": "退役"}

store_path = STORE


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
    mechs = {}
    for ev in load_events():
        kind = ev.get("type")
        if kind == "register":
            mechs[ev["id"]] = {
                "id": ev["id"],
                "location": ev.get("location", ""),
                "measure_method": ev.get("measure_method", ""),
                "status": "試行中",
                "registered_at": ev["ts"],
                "last_judged_at": "",
                "last_judgment": "",
                "next_review_date": ev.get("next_review_date", ""),
                "consecutive_zero_harvest": 0,
                "history": [],
            }
        elif kind == "judge" and ev["id"] in mechs:
            m = mechs[ev["id"]]
            m["last_judgment"] = ev["verb"]
            m["last_judged_at"] = ev["ts"]
            if ev.get("harvest_none"):
                m["consecutive_zero_harvest"] += 1
            else:
                m["consecutive_zero_harvest"] = 0
            if ev["verb"] in VERB_STATUS:
                m["status"] = VERB_STATUS[ev["verb"]]
            if ev.get("next_review_date"):
                m["next_review_date"] = ev["next_review_date"]
            m["history"].append({
                "ts": ev["ts"], "verb": ev["verb"],
                "harvest": ev.get("harvest", ""),
                "harvest_none": bool(ev.get("harvest_none", False)),
                "cost": ev.get("cost", ""),
                "cost_class": ev.get("cost_class", ""),
                "note": ev.get("note", ""),
            })
    return mechs


def append(ev):
    store_path.parent.mkdir(parents=True, exist_ok=True)
    with store_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def fail(msg):
    print(f"STATUS: FAILED\n{msg}", file=sys.stderr)
    sys.exit(1)


def valid_date(s):
    try:
        date.fromisoformat(s)
        return True
    except (ValueError, TypeError):
        return False


def main():
    global store_path
    ap = argparse.ArgumentParser(
        description="Mechanism effect review (§5.3) — six-verb definitions "
                    "are canonical in this file's docstring")
    ap.add_argument("--store", default="", help="override store path (testing)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register")
    p_reg.add_argument("--id", required=True,
                       help="stable id, e.g. cron:xxx / skill:xxx / script:xxx / rule:xxx")
    p_reg.add_argument("--location", required=True)
    p_reg.add_argument("--measure-method", default="")
    p_reg.add_argument("--next-review", default="", help="YYYY-MM-DD")

    p_judge = sub.add_parser("judge")
    p_judge.add_argument("--id", required=True)
    p_judge.add_argument("--verb", required=True, choices=VERBS)
    p_judge.add_argument("--harvest", default="")
    p_judge.add_argument("--harvest-none", action="store_true",
                         help="explicitly record zero harvest")
    p_judge.add_argument("--cost", default="")
    p_judge.add_argument("--cost-class", default="",
                         choices=["", "1", "2", "3", "4"],
                         help="§5.3 cost class: 1=produces results, 2=existence "
                              "has value, 3=for safety, 4=no value")
    p_judge.add_argument("--note", default="")
    p_judge.add_argument("--next-review", default="", help="YYYY-MM-DD")

    sub.add_parser("stale")
    sub.add_parser("list")

    args = ap.parse_args()
    if args.store:
        store_path = Path(args.store)

    mechs = build_state()

    if args.cmd == "register":
        # The gate: no measure method or no review date -> refuse.
        if not args.measure_method or not args.next_review:
            fail("registration refused (gate): both --measure-method and "
                 "--next-review are required — a mechanism without a way "
                 "to be judged is not added")
        if not valid_date(args.next_review):
            fail(f"--next-review must be YYYY-MM-DD, got {args.next_review!r}")
        if args.id in mechs:
            fail(f"mechanism {args.id} is already registered")
        append({"type": "register", "id": args.id, "location": args.location,
                "measure_method": args.measure_method,
                "next_review_date": args.next_review, "ts": now_iso()})
        print(f"STATUS: OK\nregistered mechanism {args.id} [試行中], "
              f"next review {args.next_review}")
    elif args.cmd == "judge":
        m = mechs.get(args.id)
        if not m:
            fail(f"no mechanism {args.id}")
        if not args.cost:
            fail("judge requires --cost (a judgment needs both harvest and cost)")
        if not args.harvest and not args.harvest_none:
            fail("judge requires --harvest, or --harvest-none to record "
                 "zero harvest explicitly")
        if args.harvest and args.harvest_none:
            fail("--harvest and --harvest-none are mutually exclusive")
        if args.next_review and not valid_date(args.next_review):
            fail(f"--next-review must be YYYY-MM-DD, got {args.next_review!r}")
        append({"type": "judge", "id": args.id, "verb": args.verb,
                "harvest": args.harvest, "harvest_none": args.harvest_none,
                "cost": args.cost, "cost_class": args.cost_class,
                "note": args.note, "next_review_date": args.next_review,
                "ts": now_iso()})
        mechs = build_state()
        m = mechs[args.id]
        print(f"STATUS: OK\njudged {args.id}: {args.verb} -> [{m['status']}]")
        if m["consecutive_zero_harvest"] >= 2:
            print("---FLAGS---\n"
                  f"WARNING: {args.id} has {m['consecutive_zero_harvest']} "
                  "consecutive zero-harvest judgments — retirement trigger: "
                  "judge shrink (整理) or retire (退役) on the spot")
    elif args.cmd == "stale":
        today = datetime.now(JST).date()
        rows = []
        for m in sorted(mechs.values(), key=lambda x: x["id"]):
            reasons = []
            if m["next_review_date"] and valid_date(m["next_review_date"]) \
                    and date.fromisoformat(m["next_review_date"]) < today:
                reasons.append(f"review overdue (due {m['next_review_date']})")
            if m["consecutive_zero_harvest"] >= 2:
                reasons.append(
                    f"{m['consecutive_zero_harvest']} consecutive zero harvests")
            if reasons:
                rows.append((m, reasons))
        print("STATUS: OK")
        if not rows:
            print("(nothing stale)")
        for m, reasons in rows:
            print(f"{m['id']} [{m['status']}] " + "; ".join(reasons))
    elif args.cmd == "list":
        print("STATUS: OK")
        if not mechs:
            print("(no mechanisms registered)")
        for m in sorted(mechs.values(), key=lambda x: x["id"]):
            print(f"{m['id']} [{m['status']}] location: {m['location']}")
            print(f"    measure: {m['measure_method']}")
            print(f"    next review: {m['next_review_date'] or '-'}"
                  f" / last judgment: {m['last_judgment'] or '-'}"
                  f" / zero-harvest streak: {m['consecutive_zero_harvest']}")


if __name__ == "__main__":
    main()
