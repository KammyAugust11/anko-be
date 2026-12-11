# Memory Observability — 記憶の観測（P0）

> **Summary (EN):** A personal agent's long-term memory fails silently: the
> nightly consolidation job stops running, recall quietly degrades after a
> rename or demotion, numbers drift between copies. This document describes
> the "P0 observability" layer we run in production: (1) a hot layer capped
> at 15 KB that holds conclusions plus pointers only, detail living in a
> warm layer; (2) a demotion archive — items leaving the hot layer with no
> warm home are appended verbatim with a date, never deleted; (3) a
> heartbeat — the nightly sort writes ok/skipped/failed plus the recall
> score to JSON, and a morning check reports only when the heartbeat is
> stale (>36 h) or failed; skipped runs must still write, or the check
> false-alarms; (4) a recall regression test — fixed questions built from
> real memories, recall@5 measured every night against a baseline (adding
> JP/EN synonym expansion to the query lifted our score from 29/32 to
> 31/32, because the compressed hot layer is written in English while
> queries arrive in Japanese); (5) a numbers ledger — one canonical table
> (item / current value / confirmed date / source / history), old values
> move to the history column; (6) a workspace audit — stray files at the
> workspace root checked against a recorded baseline, and asset-registry
> paths checked against disk (parts adopted from
> sousOS-RS/muse-file-management-system, MIT).
>
> Scripts: `scripts/sort_heartbeat_check.py`,
> `scripts/recall_regression.py`, `scripts/workspace_audit.py`.

## 前提：記憶は静かに壊れる

個人エージェントの長期記憶は、壊れる時に音を立てません。

- 夜間の記憶仕分けジョブが止まっても、誰も気づかない。記録は凍り、人格は少しずつずれる。
- ファイルの改名・降格・圧縮で想起が劣化しても、会話は普通に続く。「思い出せない」が増えていることに気づくのは、だいぶ後。
- 数字は写しが増えるほど食い違う。古い値と新しい値が混ざり、自信満々に古い方を答える。

人間の脳も同じ弱さを持ちますが、人間と違ってエージェントの記憶は**測れます**。P0（観測）は、改善の前にまず「壊れたら見える」状態を作る段階です。以下は実運用中の構成を一般化したものです。

## 1. ホット層は15KB上限の索引

常時読み込まれる記憶ファイル（ホット層）は、**結論＋ポインタだけ**に絞り、サイズ上限を機械的に守ります。私たちの運用値は15,000バイト（試行中。以前は35KBで、大きすぎると判断して締めました）。

- ホット層に書くのは「確定した結論」と「詳細のある場所へのポインタ（ファイルパス）」だけ。
- 経緯・詳細・注記はウォーム層（人物／グループファイル、プロジェクト記録、専用ファイル）へ。
- 夜間仕分けが上限超過を検出したら、大きい項目から順に降格を適用して上限以下に戻す。
- ポインタ方式である以上、ポインタ先の実在チェックが生命線になる（夜間仕分けで毎回照合し、壊れたポインタは列挙する。自動では直さない）。

上限の数値そのものより、「上限があり、超えたら機械的に降格が走る」ことが大事です。上限が無い索引は、放っておくと本文に戻ります。

## 2. 降格アーカイブ：降格は削除ではない

ホット層から降格する項目のうち、ウォーム層に行き先が無いもの（専用ファイルを作るほどのまとまりがなく、どの分類にも属さないもの）は、**降格アーカイブ**へ元の文面をそのまま日付付きで追記してから、ホット側を編集します。

- 行き先がある詳細は従来どおりウォーム層へ移す。アーカイブは「どこにも入らないが消すには惜しい」ものの最終置き場。
- アーカイブは想起索引の対象に含める。索引に入っていないアーカイブは、ただの墓場です。
- 人間も、無意識に保持した「ゴミ」が後で役に立つことがある。消さずに冷やし、検索では引ける形にしておくのが、その再現です。

## 3. ハートビート：ジョブの生存を記録する

夜間仕分けジョブは、実施・スキップ・失敗にかかわらず、実行の最後に必ずハートビートJSONを書きます。

```json
{"ts": "2026-12-11T22:20:00+09:00", "status": "ok",
 "memory_bytes": 11446, "recall_at_5": 0.9688}
```

- `status` は `ok`（実施）/ `skipped`（材料不足でスキップ）/ `failed`。
- **スキップした回も必ず書く。** 書かないと、健全なスキップと死んだジョブが区別できず、鮮度チェックが誤警報を出します。
- 朝側の健全性チェックは、ハートビートが36時間より古い・無い・壊れている・`failed` の時**だけ**報告する。正常時は無言。
- 想起スコア（次節）を一緒に残すと、「ジョブは生きているが想起が落ちている」も同じ仕組みで見えます。

実装：`scripts/sort_heartbeat_check.py`（書き込み側は import して呼ぶことも、CLIでも可。パスは引数で上書き可能）。

## 4. 想起回帰テスト：思い出せるかを毎晩測る

実在の記憶から作った固定の質問集（私たちは32問）に対して想起検索を回し、上位5件に期待キーワードが含まれる割合 **recall@5** を毎晩測定して、ベースラインと比較します。

- 質問は「実際に聞かれそうな聞き方」で作る。期待値はキーワードのいずれかが上位5件の本文かパスに含まれれば正解。
- 索引の再構築・降格・改名のたびに数値が動く。低下したら、その変更が想起を壊したという信号。
- スコアの良否でジョブを落とさない。低下の判断は人間（と統合者）がする。テストの仕事は数値を見せること。

実測例：導入直後は29/32でした。落ちていた質問を調べると、原因は言語の壁でした。圧縮されたホット層は英語（mother / birthday / dictionary）で書かれているのに、検索クエリは日本語で来るため、正解のチャンクが沈んでいたのです。検索クエリに日英の同義語展開を入れたところ、**31/32** に改善しました。残り1件は、言及が多すぎて正解が埋もれる型で、これは検索側の次の課題として残っています。

「圧縮の言語」と「質問の言語」が違う環境では、同義語展開は安くて効く一手です。

実装：`scripts/recall_regression.py`。想起索引の形式（チャンクのJSON）に依存する部分は冒頭に明示してあるので、自分の索引形式に合わせて差し替えてください。採点は文字n-gram TF-IDF＋短語部分一致＋日付減衰の素朴な方式で、ベクトルDBは使っていません。

## 5. 数字台帳：数字の正は1か所

数字は言及が多いほど埋もれ、写しが増えるほど食い違います。後で参照されそうな数字は、台帳ファイル1つに集約します。

| 項目 | 現在値 | 確定日 | 出典 | 備考・履歴 |
|---|---|---|---|---|
| （例）辞書の語数 | 297,728語 | 2026-12-06 | リリース記録 | |
| （例）外部マージ済みPR数 | 9件 | 2026-12-10 | マージ記録 | 履歴: 7件→8件→9件 |

運用ルール：

1. **正は台帳1か所。** 他の場所の数字は写しであり、食い違ったら台帳が勝つ。ただし台帳より新しい確定記録がある場合は、台帳を更新してから答える。
2. **更新時は旧値を履歴列へ移す**（消さない）。依存先がある数字は、主張の依存メモ（`claim_deps.py`）で再確認フラグを立てる。
3. **確定したらその場で1行追加。** 概数・未検証は備考に明記し、確定値と混ぜない。
4. **夜間仕分けの鮮度検証に台帳を含める。** 確定日が古い行は「要再確認」として列挙し、推測で書き換えない。
5. 役目を終えた数字は「終了」として残す。削除しない。

台帳はウォーム層に置き、想起索引に入れます。「項目名＋値＋単位」の行が引ける形にしておくと、数字の質問で台帳そのものが想起されます。

## 6. ワークスペース監査：散らかりも観測する

記憶だけでなく、作業フォルダの散らかりも静かに進みます。2つの照合を夜間仕分けに組み込んでいます。

- **直置き監査**：ワークスペース直下のファイル一覧をベースラインとして記録し、新規の野良ファイルが増えたら列挙する。既存分は消さず、片付けは人間と相談してから。
- **資産レジストリ双方向照合**：作った資産の住所録（レジストリ）に書かれたパスが実在するかを確認する。レジストリにあって実体が無いものは、記憶の嘘です。

この2点は [sousOS-RS/muse-file-management-system](https://github.com/sousOS-RS/muse-file-management-system)（MIT）の設計からの部品取りです。本体（プロジェクト構造への移行、チャット名とフォルダ名の一致など）は既存運用と衝突するため導入せず、監査の考え方だけを取り込み、自前スクリプトで実装しました。帰属は [NOTICE](../NOTICE) にも記載しています。

実装：`scripts/workspace_audit.py`（`--baseline` で現状を記録、引数なしで照合）。

## 段階の切り方

P0は「見えるようにする」だけです。次に考えているのは、降格アーカイブの項目分割と索引重み付け、連想グラフの辺の自動生成、想起の使用ログと再浮上、昇格フィードバック——ただし一度に全部は入れません。観測の数値が見えてから、1段ずつ。機構は測り方と一緒に生まれる、という原則（[principles.md](principles.md)）の記憶版です。

逆に、やらないと決めていること：

- ベクトルDB／埋め込みを最初に持ち込まない（素朴な検索で測ってから）。
- 使われていない記憶を自動削除しない（降格とアーカイブで足りる）。
- 会話の全量ログを記憶にしない。
- 複数の段階を同時に有効化しない（どの変更が効いたか分からなくなる）。
