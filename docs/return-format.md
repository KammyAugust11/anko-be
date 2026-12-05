# Return Format — 制御／データ分離と部下の返却契約

> **Summary (EN):** Every subordinate return begins with a machine-readable
> control header — `STATUS: ok | anomaly | needs_decision`, plus FLAGS when
> needed — so the integrator reads the control plane first and only then
> decides how to handle the body. The body is fixed: conclusion first (at
> most five lines), evidence with sources, confirmed facts, and —
> never omissible — unconfirmed items, contradictions and exceptions,
> followed by the decisions the integrator must make and a verification
> checklist. The goal is not "short" but "no duplication": raw dumps are
> refused, evidence is never trimmed. The same shape applies to script
> output: body plus a FLAGS section.

## 1. 制御ヘッダ（1行目・機械可読）

部下の返却は、必ずこの1行から始まります。

```
STATUS: ok | anomaly | needs_decision
```

異常や判断事項がある場合は `FLAGS: <短いタグ列>` を添えます。統合者はこの行を先に読み、本文（データプレーン）の読み方・捌き方を決めます。

これは Cell のメールボックスの思想です。制御とデータを混ぜると、受信側は全文を読まないと「緊急かどうか」すら分かりません。分離すれば、制御行だけで振り分けができます。

スクリプト類の出力も同じ思想で統一します。本文の後に `---FLAGS---` セクションを置き、警告や要判断事項はそこへ寄せます。

## 2. 本文の契約

1. **結論**（最大5行）
2. **根拠**（出典と該当箇所。省略しない）
3. **確認できた事実**（箇条書き）
4. **未確認・矛盾・例外**（なければ「なし」と明記。ここを省略する返却は契約違反）
5. **統合者が判断すべき事項**
6. **検証用チェックリスト**（統合者が裏取りすべき点）

原則は「短く」ではなく「**重複だけを省く**」です。根拠・未確認事項・例外は、短さのために削ってはいけません。削減率や効果などの数値を出す場合は根拠を添え、根拠のない数値は「主張値」と明記します。

長文の生出力をそのまま返すことはしません。ただし根拠の引用は省略しません。

## 3. 依頼側の契約

返却の質は依頼の質で決まります。統合者から部下への依頼には、次を明示します。

- **調査対象**：何を調べるか
- **判断目的**：この回答で何を決めるか
- **確認すべき一次情報**：公式・一次ソースの指定
- **未確認として残す条件**：何が分からなければ「未確認」と書くべきか
- **データ区分**：生データを渡してよい相手か、無毒化した情報のみか

さらに、深い調査の前には「一次ソースや一覧ページがどこにあるか」を逆算し、4〜6本の調査ルートをブリーフ自体に書き込みます。平らに検索させるより、ルートを設計してから歩かせる方が、帯域あたりの収穫が大きくなります。

## 4. なぜここまで固定するのか

部下の返却が自由形式だと、統合側は毎回「どこに結論があり、何が未確認なのか」を探すために帯域を使います。形式を固定すると、検証に必要な最小限だけが流れ、トークン消費と検証コストが同時に下がります。

特に効くのは4番（未確認・矛盾・例外）の固定です。部下は放っておくと「分かったこと」だけを報告しがちです。分からなかったことを必ず書かせることで、統合者は「無い情報」を「ある情報」と誤認せずに済みます。
