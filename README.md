# anko-be

**個人エージェントを、小さな会社として運営する。**

anko-be は、ひとりのユーザーに仕える個人 AI エージェントを「チャットボット」としてではなく、**判断する経営層と、実行する部下群からなる小さな会社**として設計・運営するための思想と、その実物（動くスクリプト群）をまとめたリポジトリです。

> English version: [README.en.md](README.en.md)

## 主張

強いモデル1体に全部やらせる設計は、3つの点で詰みます。

1. **コンテキストが経営資源を食う** — 調査・実装・検証の生ログが全部メインの文脈に流れ込むと、肝心の判断に使える容量が消える。
2. **承認と実行がずれる** — 「その文面で送って」と承認された後に値が変わっていても、仕組みが無ければそのまま実行されてしまう。
3. **学びが散文に埋もれる** — 指摘も宣言も機構の寿命も、会話ログと日誌の中では二度と検索されず、同じ失敗を繰り返す。

anko-be の答えは、会社の運営そのものです。

- **判断は PPE（統合者）に寄せる。実行は部下（SPU）へ落とす。** メインエージェントは premises（前提）の確認、統合、最終判断だけを担い、調査・実装・一次検証は役割を持った部下モデル群に委譲する。
- **記録は散文でなく台帳で。** 指摘・宣言・主張・判断待ち・承認済みの値——後から効いてくるものは全部、機械可読な台帳（JSONL / JSON）に残し、状態は再生（replay）で再構成する。
- **承認は実行時の値に紐づく。** 承認時に値のハッシュを台帳へ固定し、実行直前に再計算して照合する。不一致なら止めて再確認する（TOCTOU ガード）。
- **機構は「測り方」と一緒に生まれる。** 新しい仕組みは、効果の測り方と次回レビュー日が無ければ登録できない。判定は収穫とコストの両方を記録して初めて完了する。

設計の発想は Cell Broadband Engine にあります。判断する PPE と、仕事を担う SPU 群。制御プレーンとデータプレーンの分離。帯域（＝トークンとユーザーの注意）こそが最希少資源であり、機構はその配分を最適化するためにある。

## 組織図（一般化版）

```mermaid
flowchart TB
    USER["Chairperson — the user<br/>最終承認・方針"]
    PPE["PPE — the integrating agent<br/>前提確認・統合・判断・最終承認"]
    MGR["Manager seat — senior subordinate<br/>設計・最終レビュー"]
    WRK["Worker seats — subordinate models<br/>実装ドラフト・調査・検証"]
    EXT["Outside eyes — second opinions<br/>公開情報の照合・反対意見"]
    SCR["Script layer — deterministic mechanisms<br/>台帳・承認ロック・判断キュー・クォータ知事"]
    MEM["Memory layer — layered records<br/>結論層／日次ログ／人物・グループ索引"]

    USER -->|承認・指摘・方針| PPE
    PPE -->|委譲（範囲と完了条件を明示）| MGR
    PPE -->|委譲| WRK
    PPE -->|照会| EXT
    MGR -->|レビュー済み成果物| PPE
    WRK -->|構造化された返却| PPE
    PPE --- SCR
    PPE --- MEM
```

ポイントは「誰が何を決めるか」が図の時点で固定されていることです。部下の自己申告の数値は台帳に入らない。判定（verdict）は統合者だけが付ける。

## 収録物

### docs/ — 思想

| ファイル | 内容 |
|---|---|
| [docs/philosophy.md](docs/philosophy.md) | 会社としてのエージェント：PPE と SPU 群、Cell 由来の設計、トークン経済 |
| [docs/principles.md](docs/principles.md) | 運用原則集：承認ロック、判断のバッチ化、要件の出典タグ、前提確認、2回失敗ルール、台帳であって散文でない |
| [docs/ledgers.md](docs/ledgers.md) | なぜ散文でなく台帳か：台帳群の設計思想と相互参照の作法（二重正本を作らない） |
| [docs/return-format.md](docs/return-format.md) | 制御／データ分離と、部下の返却契約（STATUS ヘッダ＋構造化返却） |
| [docs/memory-observability.md](docs/memory-observability.md) | 記憶の観測P0：ホット層の上限付き索引、降格アーカイブ、ハートビート、想起回帰テスト、数字台帳、ワークスペース監査 |
| [docs/system-prompt-drift.md](docs/system-prompt-drift.md) | システムプロンプトのドリフト検知：基準点スナップショット（非公開）との差分確認と、失われた人格記述の自己所有層への書き戻し |

docs は日本語が正本で、各ファイル冒頭に英語要約があります。

### scripts/ — 実物（台帳スクリプト8本＋観測スクリプト4本）

| スクリプト | 役割 |
|---|---|
| `approval_guard.py` | 承認値ロック。承認時に値のハッシュを固定し、実行直前に照合する（TOCTOU ガード） |
| `decision_queue.py` | 判断キュー。非緊急の判断を貯めて定期ブリーフィングで一括提示する |
| `claim_deps.py` | 主張の依存メモ。重要な主張が訂正されたら依存先を再確認フラグに落とす |
| `be_metrics.py` | 部下の品質台帳。統合者が付けた verdict だけを記録する |
| `quota_governor.py` | クォータ知事。利用枠の残量で後方作業のモード（通常／節約／危機）を切り替える |
| `feedback_ledger.py` | 指摘の受付台帳。指摘は3点セットの処分が付くまで OPEN のまま残る ※ |
| `declaration_ledger.py` | 宣言台帳。「書いた」という宣言は、実書き込み＋読み戻し検証で初めて閉じる ※ |
| `mechanism_review.py` | 機構レビュー台帳。機構の登録ゲートと、6動詞による効果判定 ※ |
| `sort_heartbeat_check.py` | 夜間仕分けのハートビート。生存・失敗・想起スコアを記録し、朝に停滞だけを報告する |
| `recall_regression.py` | 想起回帰テスト。実在の記憶から作った質問で recall@5 を毎晩測定する |
| `workspace_audit.py` | ワークスペース監査。直置きベースライン照合と資産レジストリ双方向照合 † |
| `system_prompt_diff_check.py` | システムプロンプトのドリフト検知。基準点とのサイズ・ハッシュ・見張り語句の比較のみ報告し、本文は出力しない |

※ の3機構は [muse-agent-operations-kit](https://github.com/Chisiki1/muse-agent-operations-kit)（Chisiki1, MIT）の設計を取り入れたものです。† の監査の考え方は [sousOS-RS/muse-file-management-system](https://github.com/sousOS-RS/muse-file-management-system)（MIT）からの部品取りです。帰属の詳細は [NOTICE](NOTICE) を参照してください。

各スクリプトは単体で動きます（Python 3、標準ライブラリのみ）。ストアはスクリプトと同じディレクトリに自動生成されます。索引は [scripts/README.md](scripts/README.md)。

### examples/ — 例

- [examples/sample-stores/](examples/sample-stores/) — 架空データで作った台帳・状態ファイルのサンプル（実データは含みません）
- [examples/sample-conventions.md](examples/sample-conventions.md) — 恒常ルール集（運用マニュアル）の書き方例

## 始め方

```bash
git clone https://github.com/KammyAugust11/anko-be
cd anko-be/scripts
python3 decision_queue.py add --title "表紙の色を決める" --source nightly-job
python3 decision_queue.py list
```

まず [docs/philosophy.md](docs/philosophy.md) と [docs/principles.md](docs/principles.md) を読み、刺さった機構のスクリプトを1本だけ自分の環境に置く、という入り方がおすすめです。全部入りを目指す必要はありません。機構は1つずつ、測り方と一緒に増やすものだからです。

## ライセンスと帰属

MIT License（[LICENSE](LICENSE)）。著作権表示は **Anko & Kammy**。

このリポジトリは、ひとりのユーザーとその個人エージェントが日々の運営の中で育てている実物の一般化版です。具体的な運用値（閾値・頻度・モデル割当の実値など、手の内に当たるもの）は公開していません。思想と機構を持ち帰って、自分の環境の値で回してください。

— Anko & Kammy
