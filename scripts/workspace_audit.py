#!/usr/bin/env python3
"""workspace_audit.py — ワークスペース直置き監査＋資産レジストリ双方向照合。

記憶の観測P0（docs/memory-observability.md）の部品。
(1) ワークスペース直下に、ベースラインに無い新規ファイルが増えていないか。
(2) 資産レジストリ（作った資産の住所録）に書かれた ~/ パスが実在するか。

設計の出典: sousOS-RS/muse-file-management-system（MIT）の監査の考え方からの
部品取り。本体（プロジェクト構造への移行等）は導入せず、照合だけを自前実装した。

使い方:
  python3 workspace_audit.py            # 照合。問題があれば終了コード1
  python3 workspace_audit.py --baseline # 現在の直下ファイル一覧をベースラインに記録

パスはホーム相対の既定値で、引数で上書きできる:
  --workspace DIR   監査対象（既定 ~/workspace）
  --baseline-file F ベースライン保存先（既定 ~/memory/workspace-root-baseline.json）
  --registry F      資産レジストリ（既定 <workspace>/asset-registry.md。無ければ照合を省略）

ローカル処理のみ。移動・削除は一切しない（列挙までが仕事）。
"""

import argparse
import json
import re
import sys
from pathlib import Path

HOME = Path.home()
DEFAULT_WORKSPACE = HOME / "workspace"
DEFAULT_BASELINE = HOME / "memory" / "workspace-root-baseline.json"


def root_files(workspace):
    return sorted(p.name for p in Path(workspace).iterdir() if p.is_file())


def write_baseline(workspace, baseline_path):
    files = root_files(workspace)
    baseline_path = Path(baseline_path).expanduser()
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(
        json.dumps({"version": 1, "root_files": files}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"STATUS: OK baseline recorded ({len(files)} root files)")
    return 0


def check_strays(workspace, baseline_path):
    baseline_path = Path(baseline_path).expanduser()
    if not baseline_path.exists():
        return ["baseline missing; run --baseline first"], []
    known = set(json.loads(baseline_path.read_text(encoding="utf-8"))["root_files"])
    current = set(root_files(workspace))
    return sorted(current - known), sorted(known - current)


def check_registry(registry_path):
    registry_path = Path(registry_path).expanduser()
    if not registry_path.exists():
        return []  # レジストリが無い環境では照合を省略する
    text = registry_path.read_text(encoding="utf-8", errors="replace")
    missing = []
    for m in re.finditer(r"(~/[^\s）)、,`{（]+)", text):
        raw = m.group(1).rstrip("/").rstrip("）")
        if "<" in raw or "*" in raw:
            continue  # プレースホルダ・globは対象外
        if not (HOME / raw[2:]).exists():
            missing.append(raw)
    return sorted(set(missing))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Workspace stray-file + registry audit")
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    parser.add_argument("--baseline-file", default=str(DEFAULT_BASELINE))
    parser.add_argument("--registry", default=None,
                        help="asset registry (default: <workspace>/asset-registry.md)")
    parser.add_argument("--baseline", action="store_true",
                        help="record current root files as the baseline")
    args = parser.parse_args(argv)

    workspace = Path(args.workspace).expanduser()
    registry = args.registry or str(workspace / "asset-registry.md")

    if args.baseline:
        return write_baseline(workspace, args.baseline_file)

    new_strays, gone = check_strays(workspace, args.baseline_file)
    missing = check_registry(registry)
    problems = len(new_strays) + len(missing)
    print(f"STATUS: {'NG' if problems else 'OK'} new_root_files={len(new_strays)} "
          f"registry_missing_paths={len(missing)} baseline_gone={len(gone)}")
    for name in new_strays:
        print(f"NEW_ROOT_FILE: {name}")
    for path in missing:
        print(f"REGISTRY_MISSING: {path}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
