#!/usr/bin/env python3
"""sort_heartbeat_check.py — 夜間仕分けジョブの健全性ハートビート。

記憶の観測P0（docs/memory-observability.md）の部品。
夜間仕分けジョブが毎回の実行の最後にハートビートを書き、
朝側（ブリーフィング等）がこれを読んで「昨夜の仕分けが生きていたか」を確認する。
ジョブが静かに失敗し続ける経路を検知するためのもの。

ハートビートファイル（既定）: ~/memory/nightly-sort-heartbeat.json
形式: {"ts": ISO8601 (tz付き), "status": "ok"|"skipped"|"failed",
       "memory_bytes": int, "recall_at_5": float|null}

使い方:
  # 確認（既定）: ts が36時間以内なら STATUS: OK / 終了コード0、
  #               古い・無い・壊れているなら STATUS: STALE / 終了コード1
  python3 sort_heartbeat_check.py [check] [--max-age-hours 36] [--path FILE]

  # 書き込み（夜間仕分け側。スキップした回も必ず書く）:
  python3 sort_heartbeat_check.py write --status ok --memory-bytes 12345 --recall-at-5 0.95
  python3 sort_heartbeat_check.py write --status skipped
  python3 sort_heartbeat_check.py write --status failed

夜間仕分けワーカーは import してもよい:
  from sort_heartbeat_check import write_heartbeat
  write_heartbeat(status="ok", memory_bytes=..., recall_at_5=...)

パスはホーム相対の既定値で、--path / 引数で上書きできる。
ローカル処理のみ。ネットワーク・外部送信なし。
"""

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

HOME = Path.home()
HEARTBEAT_PATH = HOME / "memory" / "nightly-sort-heartbeat.json"
MEMORY_PATH = HOME / "MEMORY.md"
VALID_STATUSES = ("ok", "skipped", "failed")
DEFAULT_MAX_AGE_HOURS = 36


def write_heartbeat(status, memory_bytes=None, recall_at_5=None,
                    path=HEARTBEAT_PATH, memory_path=MEMORY_PATH):
    """ハートビートを書く。夜間仕分けが import して呼ぶ想定のヘルパー。

    status: "ok"（仕分け実施）/ "skipped"（しきい値ゲートでスキップ）/ "failed"
    memory_bytes: 実行時点のホット層ファイルのバイト数（不明なら None →
                  memory_path から実測する。実測もできなければ None のまま書く）
    recall_at_5: 想起回帰テストの recall@5（測っていない回は None）
    戻り値: 書いた dict。
    """
    if status not in VALID_STATUSES:
        raise ValueError(f"status must be one of {VALID_STATUSES}, got {status!r}")
    if memory_bytes is None:
        try:
            memory_bytes = Path(memory_path).stat().st_size
        except OSError:
            memory_bytes = None
    payload = {
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": status,
        "memory_bytes": memory_bytes,
        "recall_at_5": recall_at_5,
    }
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    # 書き込み途中で読まれても壊れないよう、一時ファイル経由で差し替える。
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return payload


def check_heartbeat(max_age_hours=DEFAULT_MAX_AGE_HOURS, path=HEARTBEAT_PATH, now=None):
    """ハートビートを確認する。戻り値: (ok: bool, 要約1行: str)。"""
    path = Path(path).expanduser()
    if not path.exists():
        return False, f"heartbeat file missing: {path}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return False, f"heartbeat file unreadable/corrupt: {e}"
    if not isinstance(data, dict):
        return False, f"heartbeat is not a JSON object: {type(data).__name__}"
    ts_raw = data.get("ts")
    status = data.get("status")
    if status not in VALID_STATUSES:
        return False, f"heartbeat status invalid: {status!r}"
    try:
        ts = datetime.fromisoformat(str(ts_raw))
    except (TypeError, ValueError):
        return False, f"heartbeat ts unparseable: {ts_raw!r}"
    if ts.tzinfo is None:
        # tz無しはローカル時刻として読む（書き込み側は常にtz付きだが、防御的に）。
        ts = ts.replace(tzinfo=datetime.now().astimezone().tzinfo)
    now = now or datetime.now().astimezone()
    age = now - ts
    age_h = age.total_seconds() / 3600
    summary = (
        f"last={ts.isoformat(timespec='seconds')} status={status} "
        f"memory_bytes={data.get('memory_bytes')} recall_at_5={data.get('recall_at_5')} "
        f"age={age_h:.1f}h"
    )
    if age > timedelta(hours=max_age_hours):
        return False, f"heartbeat too old (>{max_age_hours}h): {summary}"
    if age < timedelta(hours=-1):
        return False, f"heartbeat ts is in the future: {summary}"
    if status == "failed":
        # 記録自体は新しいが、仕分けが失敗を自己申告している。
        return False, f"nightly sort reported failure: {summary}"
    return True, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Nightly-sort heartbeat check/write")
    parser.add_argument("--path", default=str(HEARTBEAT_PATH),
                        help="heartbeat file (default: %(default)s)")
    sub = parser.add_subparsers(dest="cmd")
    cp = sub.add_parser("check", help="check heartbeat freshness (default)")
    cp.add_argument("--max-age-hours", type=float, default=DEFAULT_MAX_AGE_HOURS)
    wp = sub.add_parser("write", help="write a heartbeat (nightly sort side)")
    wp.add_argument("--status", required=True, choices=VALID_STATUSES)
    wp.add_argument("--memory-bytes", type=int, default=None)
    wp.add_argument("--memory-file", default=str(MEMORY_PATH),
                    help="hot-layer file measured when --memory-bytes is omitted")
    wp.add_argument("--recall-at-5", type=float, default=None)
    args = parser.parse_args(argv)

    if args.cmd == "write":
        payload = write_heartbeat(
            status=args.status,
            memory_bytes=args.memory_bytes,
            recall_at_5=args.recall_at_5,
            path=args.path,
            memory_path=args.memory_file,
        )
        print(f"STATUS: OK heartbeat written: {json.dumps(payload, ensure_ascii=False)}")
        return 0

    max_age = getattr(args, "max_age_hours", DEFAULT_MAX_AGE_HOURS)
    ok, summary = check_heartbeat(max_age_hours=max_age, path=args.path)
    print(f"STATUS: {'OK' if ok else 'STALE'} {summary}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
