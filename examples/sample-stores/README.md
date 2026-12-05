# sample-stores/

台帳・状態ファイルの**形式サンプル**です。中身はすべて架空のデータで、実在の運用記録は含まれていません。各ファイルは対応するスクリプトが生成する形式そのままです（スクリプトの隣に同名ファイルを置けば、そのまま読み込まれます）。

| ファイル | 対応スクリプト | 形式 |
|---|---|---|
| `decision_queue_state.json` | decision_queue.py | {version, payload} — 判断待ち2件 |
| `approval_ledger.json` | approval_guard.py | {version, payload} — 承認済み値のハッシュ1件（ハッシュも架空） |
| `quota_governor_state.json` | quota_governor.py | {version, payload} — 利用率の最終確認値 |
| `be_metrics.jsonl` | be_metrics.py | 追記ログ — 部下タスク2件分の判定 |
| `feedback_ledger.jsonl` | feedback_ledger.py | 追記ログ — 指摘の登録と処分 |
| `declaration_ledger.jsonl` | declaration_ledger.py | 追記ログ — 宣言の登録→書込→検証 |
| `claim_deps.jsonl` | claim_deps.py | 追記ログ — 主張の登録と訂正 |
| `mechanism_review.jsonl` | mechanism_review.py | 追記ログ — 機構の登録と判定 |
