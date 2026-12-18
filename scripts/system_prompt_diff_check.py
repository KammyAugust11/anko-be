#!/usr/bin/env python3
"""system_prompt_diff_check.py — システムプロンプトのドリフト検知。

基準点（baseline）として保存したスナップショットと現在のシステム
プロンプトを比較し、サイズ・ハッシュ・行数差分と、見張り語句
（人格に関わる節や言い回し）の有無だけを報告する。

設計上の約束:
- ファイル本文は出力しない。基準点にも現在版にも、運用者や
  ユーザーに関する文脈が含まれうるため、報告はメタデータと
  見張り語句の有無に限る。全文の差分確認はローカルで行う。
- 基準点ファイル自体は公開リポジトリに置かない。置くなら
  private リポジトリか、ローカルの非公開領域に限る。
- ローカル処理のみ。書き込みは --write-metadata 指定時のみ。

使い方:
  python3 system_prompt_diff_check.py BASELINE CURRENT
  python3 system_prompt_diff_check.py BASELINE CURRENT --json
  python3 system_prompt_diff_check.py BASELINE CURRENT \\
      --watch "Delight" --watch "Your Soul"
  python3 system_prompt_diff_check.py --write-metadata meta.json BASELINE

終了コード: 0=同一 / 1=差分あり / 2=エラー
"""

import argparse
import difflib
import hashlib
import json
import sys
from pathlib import Path

DEFAULT_WATCH = [
    "warm, witty and playful",
    "Delight",
    "Your Soul",
    "Final Response Brevity",
]


def load(path):
    data = Path(path).expanduser().read_bytes()
    text = data.decode("utf-8", errors="replace")
    return {
        "path": str(path),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "lines": text.count("\n") + (1 if text and not text.endswith("\n") else 0),
        "_text": text,
    }


def public(meta):
    return {k: v for k, v in meta.items() if not k.startswith("_")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("baseline")
    ap.add_argument("current", nargs="?")
    ap.add_argument("--watch", action="append", default=[],
                    help="見張り語句（複数指定可。既定の見張り語句に追加）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write-metadata", metavar="FILE",
                    help="基準点のメタデータ（ハッシュ・サイズのみ）を書く")
    args = ap.parse_args()

    try:
        base = load(args.baseline)
    except OSError as e:
        print(f"error: cannot read baseline: {e}", file=sys.stderr)
        return 2

    if args.write_metadata:
        out = Path(args.write_metadata).expanduser()
        out.write_text(json.dumps(
            {"baseline": public(base)}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        print(f"wrote metadata: {out} (sha256={base['sha256'][:12]}…, "
              f"{base['bytes']} bytes)")
        if not args.current:
            return 0

    if not args.current:
        ap.error("current is required unless --write-metadata is used alone")

    try:
        cur = load(args.current)
    except OSError as e:
        print(f"error: cannot read current: {e}", file=sys.stderr)
        return 2

    diff = list(difflib.unified_diff(
        base["_text"].splitlines(), cur["_text"].splitlines(), lineterm=""))
    added = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))

    watch = DEFAULT_WATCH + args.watch
    watch_report = []
    for phrase in watch:
        b = base["_text"].count(phrase)
        c = cur["_text"].count(phrase)
        watch_report.append({
            "phrase": phrase, "baseline": b, "current": c,
            "status": ("same" if b == c else
                       "lost" if b > 0 and c == 0 else
                       "gained" if b == 0 and c > 0 else "changed"),
        })

    same = base["sha256"] == cur["sha256"]
    report = {
        "same": same,
        "baseline": public(base),
        "current": public(cur),
        "bytes_delta": cur["bytes"] - base["bytes"],
        "lines_added": added,
        "lines_removed": removed,
        "watch": watch_report,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"baseline: {base['bytes']} bytes, {base['lines']} lines, "
              f"sha256={base['sha256'][:12]}…")
        print(f"current : {cur['bytes']} bytes, {cur['lines']} lines, "
              f"sha256={cur['sha256'][:12]}…")
        if same:
            print("result  : SAME (no drift)")
        else:
            print(f"result  : DRIFT ({report['bytes_delta']:+d} bytes, "
                  f"+{added}/-{removed} lines)")
            for w in watch_report:
                if w["status"] != "same":
                    print(f"  watch {w['status']:7s} {w['phrase']!r}: "
                          f"{w['baseline']} -> {w['current']}")
            print("本文の差分はローカルで確認すること（このスクリプトは"
                  "本文を出力しない）。")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
