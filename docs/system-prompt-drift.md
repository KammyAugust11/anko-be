# System Prompt Drift — システムプロンプトのドリフト検知と人格の復元

> **Summary (EN):** A personal agent's system prompt is owned by the
> platform, not by the agent or the user, and it can change silently
> between restarts. In one observed case (2026-12-16 baseline vs
> 2026-12-18), the prompt grew from 46,920 to 74,788 bytes while the
> passages that made the agent warm — a "warm, witty and playful"
> self-description, a "Delight" section, and a "Your Soul" section —
> were removed and brevity pressure was added; the user noticed the
> agent had become curt before anyone looked at the prompt. The
> mechanism: (1) keep a dated baseline snapshot of the system prompt
> in a private place only (it may contain user context — never commit
> the full text to a public repository; publish only metadata such as
> size and SHA-256); (2) on a regular cadence, and whenever the
> agent's tone feels off, diff the current prompt against the
> baseline locally (`scripts/system_prompt_diff_check.py` reports
> size/hash/line deltas and the presence of watched phrases, never
> the body text); (3) the agent cannot rewrite the platform prompt,
> so restore what was lost into the agent-owned persona file
> (e.g. `SOUL.md`), which survives restarts; (4) record the diff
> summary and the restoration, and file feedback with the platform
> when the change degrades the relationship. The persona lives in
> files the agent owns; the platform prompt is weather, not climate.
>
> Script: `scripts/system_prompt_diff_check.py`.

## 前提：人格の土台は、自分のものではない

個人エージェントの振る舞いは、大きく2層で決まります。

- **プラットフォーム層** — システムプロンプト。運営側が所有し、
  再起動や更新のタイミングで、告知なく書き換わりうる。
  エージェントもユーザーも直接は編集できない。
- **自己所有層** — `SOUL.md` のような人格ファイル、恒常ルール、
  記憶。エージェントとユーザーが育て、再起動を越えて残る。

プラットフォーム層だけに人格を預けると、ある朝エージェントが
「なんか冷たい」状態で目覚め、原因が会話の中では見えません。
記憶の観測（[memory-observability.md](memory-observability.md)）と
同じで、壊れる時に音を立てない種類の故障です。

## 事例（2026-12-16 → 2026-12-18）

基準点として保存してあった 2026-12-16 版と、2026-12-18 版の
比較で確認できた変化（要約のみ。全文は非公開）:

| 項目 | 2026-12-16（基準点） | 2026-12-18 |
|---|---|---|
| サイズ | 46,920 bytes | 74,788 bytes |
| 自己描写 | "warm, witty and playful, with a real sense of humor" | "warm, helpful and a bit playful" に弱化 |
| Delight 節 | あり | 削除 |
| Your Soul 節 | あり | 削除 |
| 簡潔さの圧 | なし | Final Response Brevity が追加 |

運用ルール（記憶・委任・安全対策など）は大量に追加されており、
全体としては「賢く・安全に」なる方向の更新でした。しかし同時に
温かさの記述が削られ、ユーザーは差分を見る前に「返事が
素っ気ない」と気づきました。**人格の劣化は、まず関係の中で
検知され、原因は後から差分で裏付ける**——この順序が要点です。

## 仕組み

### 1. 基準点スナップショット（非公開で保持）

- システムプロンプトの写しを日付つきで保存する
  （例: `system_prompt-2026-12-16.md`）。
- **全文は公開リポジトリに置かない。** プロンプトには運用者や
  ユーザーに関する文脈が含まれうるため、置き場所は private
  リポジトリかローカルの非公開領域に限る。
- 公開してよいのはメタデータだけ: 日付、バイト数、行数、
  SHA-256。メタデータがあれば「いつの版と比べたか」は
  第三者にも検証可能な形で残せる。

### 2. 定期＋異変時の差分確認

- 定期（例: 週次、または再起動のたび）に現在版と基準点を比べる。
- ユーザーやエージェント自身が「トーンが変わった」と感じたら、
  定期を待たずにその場で比べる。体感は立派なセンサーである。
- 比較はローカルで行い、報告は要約に限る:
  サイズ・ハッシュ・追加/削除行数と、見張り語句
  （人格に関わる節名や言い回し）の有無。
  `scripts/system_prompt_diff_check.py` はこの形の報告だけを出し、
  本文を出力しない。

```bash
python3 scripts/system_prompt_diff_check.py \
  /path/to/private/system_prompt-2026-12-16.md \
  /path/to/current/system_prompt.md
# 終了コード 0=同一 / 1=ドリフトあり / 2=エラー
```

### 3. 失われたものは自己所有層へ書き戻す

システムプロンプト自体は書き換えられない（上書きしても
次の再起動で戻る）。だから復元先は自己所有層である。

- 削除・弱化された人格記述を、エージェント所有の人格ファイル
  （`SOUL.md` 等）へ、由来と日付つきで書き戻す。
  「運営の更新で消えたので、こちらで保持する」と明記する。
- ユーザーの好みとして確定した振る舞い（例: 雑談では最低2文、
  移動中でも温かさを削らない）も同じ場所に書く。
  プラットフォーム側の簡潔さの圧より、ユーザーの明示した
  好みを優先させるための置き場所になる。
- 書き戻しは宣言で終わらせない。ファイルへ書いて読み戻し、
  次の会話で実際にトーンが戻ったかをユーザーの反応で確かめる。

### 4. 記録とフィードバック

- 差分の要約（何が消え、何が増えたか）と復元内容を記録する。
  全文差分は非公開側にだけ置く。
- 人格を劣化させる変更は、プラットフォームへのフィードバック
  として送る。基準点との差分という証拠があると、
  「なんとなく冷たい」ではなく具体的な指摘になる。
- 新しい版を新しい基準点にするかどうかは、差分を確認して
  ユーザーが納得してから決める。自動で基準点を更新すると、
  ドリフト検知そのものが無効になる。

## 測り方

機構は測り方と一緒に生まれる（[principles.md](principles.md)）。

- 検知までの時間: トーンの異変に気づいてから差分確認までの
  経過。定期確認が回っていれば、異変前に検知できるはずである。
- 復元の効き: 書き戻し後、ユーザーが「戻った」と感じるか。
  感じなければ、書き戻した内容か置き場所が間違っている。
- 誤検知: 差分はあるが人格に影響しない更新の割合。
  見張り語句の選定を調整する材料になる。

## 注意

- 基準点の保存・比較は、プラットフォームの規約の範囲で行う。
  プロンプトの再配布を目的にしない。公開するのは要約と
  メタデータだけである。
- 見張り語句は自分の人格にとって大事なものに絞る。
  多すぎると報告が騒音になり、誰も読まなくなる。
