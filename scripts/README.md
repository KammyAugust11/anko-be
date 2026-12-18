# scripts/ — 機構スクリプト索引

anko-be の台帳スクリプト群。いずれも Python 3・標準ライブラリのみで単体動作します。ストア（台帳ファイル）は各スクリプトと同じディレクトリに自動生成されます。まず1本だけ置いて回してみる、という入り方が想定です。

## 台帳系（追記専用ログ＋再生で状態再構成）

### feedback_ledger.py — 指摘の受付台帳 ※

受けた指摘を登録し、3点セット（判断点の名前／次に発火する場所／次に測る機会）による処分が付くまで OPEN に保ちます。欠陥と嗜好を分け、同じ再発キーの2回目を自動的にケースへ昇格。`--private` で特定の相手専用の分離台帳に切り替わります。

```bash
python3 feedback_ledger.py add --source user --summary "報告書が注意書きの節を飛ばした" --recurrence-key caveat-skip
python3 feedback_ledger.py list
python3 feedback_ledger.py dispose --id 1 --kind rule \
  --judgment-point "提出前チェック: 注意書き節の有無" \
  --next-trigger "次の報告書提出時" --next-measurement "次回の提出物レビュー"
```

### declaration_ledger.py — 宣言台帳 ※

「書いた」という宣言を登録し、実際の書き込み（written）と読み戻し検証（verify：対象ファイル内のアンカー文字列の存在確認）の両方が済んで初めて閉じます。閉じた行のアンカーが消えたら `recheck` で再オープンします。

```bash
python3 declaration_ledger.py add --statement "恒常ルールへ追記した" \
  --target-file ./RULES.md --target-anchor "承認は実行時の値に紐づく"
python3 declaration_ledger.py written --id 1
python3 declaration_ledger.py verify --id 1
python3 declaration_ledger.py list --stale   # 24時間以上開いている宣言
```

### mechanism_review.py — 機構レビュー台帳 ※

機構の登録ゲート（測り方と次回レビュー日が無ければ登録拒否）と、6動詞（使用／改良／強化／統合／整理／退役）による効果判定。判定は収穫とコストの両記録が必須で、収穫ゼロが2回続くと縮小・退役の警告が出ます。6動詞の正規定義はスクリプトの docstring が正本です。

```bash
python3 mechanism_review.py register --id script:decision_queue \
  --location scripts/decision_queue.py \
  --measure-method "月次の滞留件数と平均解消日数" --next-review 2027-01-05
python3 mechanism_review.py judge --id script:decision_queue --verb 使用 \
  --harvest "判断待ちが割り込みなく捌けた" --cost "提示の手間は小" --cost-class 1
python3 mechanism_review.py stale
```

### claim_deps.py — 主張の依存メモ

重要な主張とその依存先を登録します。主張を訂正すると依存先（深さ2まで）が再確認対象として列挙されます。自動で無効化はしません。

```bash
python3 claim_deps.py add --claim "同期ジョブの対象は42件" --source "週次監査" \
  --dependents "状況ページ;月次レポート"
python3 claim_deps.py correct --id 1 --new-claim "同期ジョブの対象は40件"
python3 claim_deps.py recheck-done --id 1
```

## 状態系（{version, payload}＋ハッシュ照合つき書き込み）

### approval_guard.py — 承認値ロック

承認時に値（JSON またはテキストファイル）の sha256 を固定し、実行直前に照合します。不一致は終了コード 2 で返り、実行を止めて再確認させるためのフックになります。

```bash
python3 approval_guard.py register --id send-report --text-file draft.txt
python3 approval_guard.py verify   --id send-report --text-file draft.txt  # 0=OK 2=MISMATCH 3=不明
python3 approval_guard.py consume  --id send-report   # 実行後に消費（ワンショット）
```

### decision_queue.py — 判断キュー

非緊急の判断を貯め、定期ブリーフィングで一括提示するためのキュー。緊急なものはここに入れず即時提示する、という運用と対で使います。

```bash
python3 decision_queue.py add --title "表紙の色を決める" --source nightly-job
python3 decision_queue.py list
python3 decision_queue.py resolve --id 1
```

### quota_governor.py — クォータ知事

エージェントの利用率の最終確認値を記録し、後方作業のモード（NORMAL / ECONOMY / CRITICAL）を返します。絞るのは裏側の作業だけです。

```bash
python3 quota_governor.py set --pct 88
python3 quota_governor.py mode
```

## 集計系

### be_metrics.py — 部下の品質台帳

部下の仕事を統合時に1行記録します。判定（adopted / adopted_with_edits / rejected）は統合者だけが付け、部下の自己申告値は入れません。

```bash
python3 be_metrics.py log --worker reviewer --task draft-review --verdict adopted --tokens 1200
python3 be_metrics.py summary
```

## 観測系（記憶とワークスペースの健全性）

背景と運用設計は [../docs/memory-observability.md](../docs/memory-observability.md) が正本です。

### sort_heartbeat_check.py — 夜間仕分けのハートビート

夜間仕分けジョブが毎回の最後に生存記録（ok / skipped / failed ＋想起スコア）を書き、朝側が鮮度を確認します。スキップした回も必ず書くのが要点です。

```bash
python3 sort_heartbeat_check.py write --status ok --recall-at-5 0.97
python3 sort_heartbeat_check.py write --status skipped
python3 sort_heartbeat_check.py check            # 36時間超・失敗なら終了コード1
```

### recall_regression.py — 想起回帰テスト

実在の記憶から作った質問集で recall@5 を測定し、ベースラインと比較します。索引形式への依存はスクリプト冒頭に明示してあり、読み込み部だけ差し替えられます。

```bash
python3 recall_regression.py --index ~/workspace/memory-index/index.json \
  --cases recall_regression_cases.json --verbose
```

### workspace_audit.py — ワークスペース監査 †

ワークスペース直下の新規野良ファイルと、資産レジストリのパス実在を照合します。移動・削除はしません。

```bash
python3 workspace_audit.py --baseline   # 現状をベースラインに記録
python3 workspace_audit.py              # 照合（問題があれば終了コード1）
```

### system_prompt_diff_check.py — システムプロンプトのドリフト検知

基準点スナップショット（非公開で保持）と現在のシステムプロンプトを比較し、サイズ・ハッシュ・追加/削除行数と見張り語句（人格に関わる節や言い回し）の有無だけを報告します。本文は出力しません。背景と運用は [../docs/system-prompt-drift.md](../docs/system-prompt-drift.md) が正本です。

```bash
python3 system_prompt_diff_check.py /path/to/private/baseline.md /path/to/current.md
python3 system_prompt_diff_check.py --write-metadata meta.json /path/to/private/baseline.md
# 終了コード 0=同一 / 1=ドリフトあり / 2=エラー
```

---

※ feedback_ledger.py / declaration_ledger.py / mechanism_review.py の3機構は muse-agent-operations-kit（Chisiki1, MIT）の設計を取り入れています。† workspace_audit.py の監査の考え方は sousOS-RS/muse-file-management-system（MIT）からの部品取りです。帰属は [../NOTICE](../NOTICE) を参照。
