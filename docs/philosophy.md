# Philosophy — 会社としてのエージェント

> **Summary (EN):** A personal agent is run like a small company. One
> integrating agent (the PPE) owns premise-checking, integration and final
> judgment; subordinate models (SPUs) carry research, implementation and
> first-pass verification under named roles. The metaphor is the Cell
> Broadband Engine: bandwidth — model tokens and the user's attention — is
> the scarcest resource, so the control plane (decisions, verdicts,
> approvals) is kept strictly separate from the data plane (raw work
> product). Subordinates never grade their own work: verdicts are recorded
> by the integrator alone, in a ledger. Delegation briefs name, per step,
> the owner, the touchable scope, and the check that proves the step is
> done — fixed at brief time, not invented at report time.

## 1. なぜ「会社」なのか

個人エージェントの仕事は、実は経営の仕事です。前提を確認し、仕事を配り、成果物を検品し、間違いから学び、仕組み自体を保守する。強いモデル1体が全部を担う設計では、これらが1つの文脈の中で混線します。

会社という比喩は飾りではありません。「誰が判断し、誰が実行し、誰が検品するか」を分離するための、実務的な設計図です。

## 1.5 位置づけ：蒸留でもファインチューニングでもない

あんこBEは、モデルの蒸留でもファインチューニングでもありません。モデルの中身は変えず、その外側に記憶・台帳・検証・承認・役割分担という足場（scaffolding / harness）を積む設計です。

強いモデルは、全体を把握しているつもりで近道し、古い状態で一括上書きするような「横着な事故」を起こしえます。あんこBEの狙いは素の推論性能を上げることではなく、誰が何を承認し、何が変わり、何が変わっていないかを証拠で追えるようにして、事故率と復旧不能を下げることにあります。

この統治の仕組みは家庭用に始まりましたが、本来は企業がAIに仕事を任せるときに必要になるものと同じです。軽いモデル＋足場が、重いモデル単体より信頼できる場面があるのは、そのためです。モデルを替えても足場は持ち越せます。

> **Positioning (EN):** Anko BE is neither distillation nor fine-tuning. It does not change the model itself; it builds scaffolding around it — memory, ledgers, verification, approvals, and role separation. A strong model can still take shortcuts, overwriting current work with a stale state. The aim is not higher raw reasoning performance but traceability: who approved what, what changed, and what provably did not. These governance mechanisms began in a household, but they are the same mechanisms an organisation needs before delegating real work to AI — which is why a lighter model with scaffolding can be more trustworthy than a heavier model alone, and why the scaffolding survives a model swap.

## 2. PPE と SPU

- **PPE（統合者）**：メインエージェント。前提確認、委譲の設計、成果物の統合と検品、ユーザーへの最終回答、承認の取得——判断だけを担う。自分で調べ物や実装に潜るのは例外扱いにする。潜るたびに判断の帯域が減るからです。
- **SPU（部下群）**：役割を持った部下モデル。たとえば「課長」席は設計と最終レビュー、「平社員」席は実装ドラフト、控え席は短い草稿の高速生成、外の目（セカンドオピニオン）の席は公開情報の照合と反対意見。モデルごとに得意と枠（トークン上限・ペーシング）が違うので、役割で使い分ける。
- **スクリプト層**：決定論で済む仕事はモデルにやらせない。台帳の読み書き、ハッシュ照合、差分検出、定時チェックはスクリプトが担う。エージェントは判断だけをする（script-first の原則）。

この分離の狙いは能力の最大化ではなく、**帯域の配分**です。PPE の文脈には「判断に必要な最小限」だけを上げ、部下の返却は構造化フォーマット（[return-format.md](return-format.md)）で圧縮する。部下の生出力をそのまま統合側に流すのは、帯域の浪費として扱います。

## 3. Cell 由来の設計

発想の原型は Cell Broadband Engine です。

- **制御プレーン／データプレーンの分離**：部下の返却は機械可読な制御ヘッダ（STATUS 行）から始まる。統合者はまず制御行だけを読んで捌き方を決め、それから本文を読む。スクリプトの出力も「本文＋FLAGS」の形に統一する。
- **二重バッファリング**：部下が走っている間、統合者は次の素材と検証手順を並行して用意する。転送と計算を重ねる。
- **構造的分離**：部下には必要最小限の権限しか渡さない。外部の部下にコネクタの認証情報を渡すことは決してしない。委譲のたびに「触ってよい範囲」を明示する。
- **楽観的並行性**：台帳ファイルは `{version, payload}` 形式で持ち、書き込み前にハッシュを照合する。競合したら上書きせず、競合として報告する。

## 4. トークン経済

トークンは電気代であり、同時に PPE の帯域そのものです。だから運営は経済として設計します。

- **品質台帳**（`be_metrics.py`）：部下の仕事は統合時に1行ずつ記録する。誰が、何トークンで、統合者の判定（採用／修正して採用／却下）は何だったか。**部下の自己申告の数値は台帳に入れない。** 判定は統合者だけが付ける。この台帳が「部下に任せると本当に品質と速度が上がるのか」の ground truth になる。
- **クォータ知事**（`quota_governor.py`）：エージェント自身の利用枠を DVFS のように扱う。残量が減れば後方作業（部下への相談、重い定期処理）のモードを落とす。会話そのものは絞らない。絞るのは裏側だけ。
- **返却フォーマットの標準化**：結論は先に、根拠は省略せず、重複だけを省く。長い生ダンプを返させるのは禁止。

## 5. 委譲の作法

委譲ブリーフには、ステップごとに次を固定して書きます。完了条件を報告時に発明させないためです。

1. **担当**（誰がやるか）
2. **触ってよい範囲**（どのファイル／どの情報までか）
3. **完了の証明**（何をもって終わりとするか。検証方法まで）

そして **2回失敗したら止まる**。同じステップやツール呼び出しが2回失敗したら、部下は粘らずに「何が失敗したか」を報告して止まる。粘りは帯域の浪費であり、失敗の情報こそが統合者の判断材料だからです。

## 6. 記憶は層で持つ

記憶もまた会社の運営資産です。構造は層に分けます。

- **結論層**：長期記憶としてキュレーションされた事実・決定・嗜好。常に読み込まれる前提になる層。
- **日次ログ**：その日の出来事の生記録。結論層へ昇格させるかは夜間の仕分けで決める。
- **人物／グループ索引**：関係者ごとのページと索引。必要なときにだけ引く。
- **連想インデックス**：上記から自動生成される連想用の索引（生成物であり、正本は元の記録側に置く。二重正本を作らない）。

長期に参照されない項目は、忘却曲線に倣って結論層から降格させる。記憶は「貯める」ものではなく「仕分けし続ける」ものです。

## 7. 個人データの所有権

台帳と記憶には「誰のデータか」があります。本人のデータ、家族のデータ、特定の相手との私的なやり取りのデータは、置き場所を分離します。たとえば、ある相手から受けた指摘は、その人の分離台帳にだけ置き、他の誰にも見せない——という設計を台帳側（`feedback_ledger.py` の `--private`）で担保します。分離は運用者の注意力に頼らず、仕組みで守るものです。
