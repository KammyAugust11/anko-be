# なぜ散文でなく台帳か

> **English summary.** Prose memory drifts: it cannot be counted,
> diffed, or mechanically checked, and two prose records of the same
> fact quietly diverge. Anko BE therefore keeps everything that must
> not be forgotten, double-counted, or silently rewritten in small
> append-only ledgers (JSONL event logs, state rebuilt by replay, or
> versioned JSON with hash-checked writes). Each ledger owns exactly
> one kind of fact and references the others by id instead of copying
> content — no double source of truth. The family: approval lock,
> decision queue, claim dependencies, subordinate quality metrics,
> quota governor, feedback intake, declarations, and mechanism review.
> Three of them (feedback, declaration, mechanism review) and the six
> judgment verbs are adapted from Chisiki1/muse-agent-operations-kit
> (MIT); see NOTICE.

## 散文の問題

エージェントの「覚えている」は散文で書かれます。散文は読みやすい
反面、数えられず、差分が取れず、機械的に照合できません。同じ事実を
2か所に書けば静かに食い違い、どちらが正かは誰にも分からなくなります。
「記録したはず」「承認済みのはず」「指摘は対応したはず」は、散文の
中では検証不能な主張です。

台帳はこの逆です。1行1イベント、追記のみ、状態は再生で再構築。
数えられ、検索でき、期限超過や未処分を機械的に列挙できます。
エージェントは判断だけをし、数える・照合する・列挙するのは
スクリプトの仕事になります（script-first）。

## 台帳群の地図

| 台帳 | 所有する事実 | 閉じ方・判定 |
|---|---|---|
| approval_guard | 承認された正確な値のハッシュ | 実行直前照合、不一致で停止、実行後消費 |
| decision_queue | 判断待ちの項目 | ユーザーが決めた後に解決記録 |
| claim_deps | 重要な主張と依存先 | 訂正で依存先を要再確認に旗立て |
| be_metrics | 部下タスクと統合者の判定 | 判定は統合者のみ、自己申告数値は入れない |
| quota_governor | 利用枠の読み取り値と運転モード | 時刻つき保持、古い値を現在値と誤認させない |
| feedback_ledger | 指摘の受け付けと処分 | 判断点／次の発火場所／次の測定機会の3点セット必須 |
| declaration_ledger | 書き込みを伴う宣言 | 書き込み＋読み戻し確認で閉じる |
| mechanism_review | 機構の測り方と存廃判定 | 6動詞、収穫とコストの両方必須 |

## 設計の作法

### 二重正本を作らない

各台帳は1種類の事実だけを所有し、他はIDや参照で指します。例えば
指摘台帳は「事例」の実体を持たず、日次ログの予測誤差記録を参照
します。機構レビュー台帳は機構の所在を複写せず、判定だけを持ちます。
複写した瞬間に、どちらが正本か分からなくなります。

### 追記イベントログ＋再生

JSONL台帳はイベントの追記のみで、現在状態は再生して再構築します。
履歴がそのまま監査証跡になり、「いつ何が起きたか」を後から辿れます。
上書き型の状態ファイル（判断キュー、承認、クォータ）は
`{version, payload}` 形式で、書き込み前に読み込み時のハッシュと
照合します。競合したら上書きせずに止まります（楽観的並行制御）。

### 閉じる条件をスクリプトが検証する

台帳の価値は、閉じ方の規律を人（エージェント）の善意でなく
スクリプトの検証に置くことです。

- 指摘の処分は3点セットが揃わないと受け付けない。その場しのぎで
  閉じる場合は理由が必須。同型の指摘が2回目に来たら自動的に
  事例として成立する。
- 宣言は対象ファイルにアンカー文字列が実在しないと検証を通らない。
- 機構は測り方とレビュー日なしに登録できない。判定は収穫とコストの
  両方がないと成立しない。

### プライベートな源泉は分離台帳へ

特定の相手先からの指摘など、他の文脈に混ぜてはいけない材料は、
分離した台帳に置き、本体台帳には一切載せません。出力もIDと状態だけに
絞り、内容がログやブリーフィングへ漏れないようにします。分離は
「見せない約束」でなく「置き場所の構造」で実現します。

### 欠陥と好みを分ける

決まっていたことの不履行は欠陥、言われて初めて分かる好みは欠陥に
数えません。この切り分けがないと、指摘台帳は「エージェントの失敗
一覧」になってしまい、好みの学習が失敗として記録され続けます。

### 棚卸しは定常業務に相乗りさせる

未処分の指摘、期限を過ぎた宣言、レビュー日を過ぎた機構は、週次・
日次の定常チェックで機械的に列挙して表面化します。台帳は書いて
終わりではなく、列挙されて初めて効きます。列挙は差分原則に従い、
前回からの変化だけを報告します。
