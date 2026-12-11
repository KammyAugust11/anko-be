#!/usr/bin/env python3
"""recall_regression.py — 想起索引の回帰テスト（recall@5 測定）。

記憶の観測P0（docs/memory-observability.md）の部品。
想起索引に対して固定のテストケース集を検索し、上位5件に期待キーワードが
含まれる割合（recall@5）を測る。索引の再構築・ファイル改名・降格などで
想起が静かに壊れたら、数値の低下として見えるようにするためのもの。

索引形式への依存（差し替えポイント）:
  既定では次のJSON形式の索引を読む:
    {"built_at": "...", "chunks": [
       {"text": "...", "path": "...", "entities": ["..."], "date": "YYYY-MM-DD"|null},
       ...]}
  自分の索引形式が違う場合は、RecallIndex.__init__ の読み込み部だけを
  差し替えればよい（チャンクを上記キーを持つdictの列に変換する）。
  検索の採点（文字n-gram TF-IDF＋短語部分一致＋エンティティブースト＋
  日付減衰）はこのファイル内に自己完結している。実運用の検索側と採点を
  揃えたい場合は、どちらかを変更したらもう一方も追随させること。

テストケース（既定 ~/workspace/scripts/recall_regression_cases.json）:
  [{"query": "...", "expect_any": ["キーワード", ...]}, ...]
  上位5件のチャンク本文またはパスに expect_any のいずれかが含まれれば正解。
  質問は実在の記憶から作る。私的な記録はケースに使わない。

ベースライン（既定 ~/memory/recall-regression-baseline.json）:
  {date, recall_at_5, cases, passed} を保存。既存があれば前回値との差分を表示。

日英同義語展開:
  圧縮された記憶が英語、クエリが日本語、という環境では言語の壁で正解が
  沈む。SYNONYMS に自分の環境で頻出する対応を足すと効く（実測で
  29/32 → 31/32 に改善した例がある）。

使い方:
  python3 recall_regression.py [--index FILE] [--cases FILE] [--baseline FILE]
                               [--top 5] [--no-save] [--verbose]

終了コード: 0 = 測定完了（数値の良否では落とさない。低下の判断は呼び出し側）。
索引が無い・ケースが読めない場合は 1。
ローカル処理のみ。ネットワーク・外部送信なし。
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

HOME = Path.home()
DEFAULT_INDEX = HOME / "workspace" / "memory-index" / "index.json"
DEFAULT_CASES = HOME / "workspace" / "scripts" / "recall_regression_cases.json"
DEFAULT_BASELINE = HOME / "memory" / "recall-regression-baseline.json"
NGRAM = 3

# 日英同義語展開の例。自分の環境の頻出語に合わせて増やす。
SYNONYMS = {
    "母": ["mother"], "誕生日": ["birthday"], "辞書": ["dictionary"],
    "仕事": ["work"], "会社": ["company"], "家": ["home"],
    "mother": ["母"], "birthday": ["誕生日"], "dictionary": ["辞書"],
}


def char_ngrams(text, n=NGRAM):
    text = re.sub(r"\s+", "", text.lower())
    if len(text) < n:
        return [text] if text else []
    return [text[i:i + n] for i in range(len(text) - n + 1)]


def expand_query_terms(terms):
    expanded = list(terms)
    for t in terms:
        for syn in SYNONYMS.get(t, []):
            if syn not in expanded:
                expanded.append(syn)
    return expanded


class RecallIndex:
    """索引JSONを1回読み込み、採点して検索する。読み込み部が差し替えポイント。"""

    def __init__(self, index_path=DEFAULT_INDEX):
        data = json.loads(Path(index_path).expanduser().read_text(encoding="utf-8"))
        self.chunks = data["chunks"]  # 各要素: text / path / entities / date
        self.built_at = data.get("built_at")
        self.chunk_grams = []
        df = Counter()
        for ch in self.chunks:
            grams = char_ngrams(ch["text"])
            self.chunk_grams.append(Counter(grams))
            for g in set(grams):
                df[g] += 1
        self.df = df
        self.n_docs = len(self.chunks)

    def _idf(self, g):
        return math.log((self.n_docs + 1) / (self.df.get(g, 0) + 1)) + 1.0

    def search(self, query, top=5):
        """上位 top 件のチャンクを返す。"""
        terms = expand_query_terms(query.split())
        query_grams = []
        short_terms = []
        for t in terms:
            if len(re.sub(r"\s+", "", t)) < NGRAM:
                short_terms.append(t)
            else:
                query_grams.extend(char_ngrams(t))
        if not query_grams and not short_terms:
            return []
        short_df = {t: sum(1 for ch in self.chunks if t in ch["text"])
                    for t in short_terms}
        today = date.today()
        scored = []
        for ch, counts in zip(self.chunks, self.chunk_grams):
            score = 0.0
            for g in query_grams:
                c = counts.get(g, 0)
                if c:
                    score += (1.0 + math.log(c)) * self._idf(g)
            short_hit = False
            for t in short_terms:
                c = ch["text"].count(t)
                if c:
                    short_hit = True
                    short_idf = math.log((self.n_docs + 1) / (short_df[t] + 1)) + 1.0
                    score += (1.0 + math.log(c)) * short_idf
            if score <= 0:
                continue
            if query_grams and not short_hit:
                distinct_q = set(query_grams)
                covered = sum(1 for g in distinct_q if counts.get(g, 0))
                if covered / len(distinct_q) < 0.5:
                    continue
            boost = 1.0
            for t in terms:
                if t in ch.get("entities", []):
                    boost *= 1.5
            score *= min(boost, 2.25)
            if ch.get("date"):
                age = (today - date.fromisoformat(ch["date"])).days
                if age > 0:
                    score *= 0.85 ** (age / 180)
            scored.append((score, ch))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ch for _score, ch in scored[:top]]


def run_regression(top=5, cases_path=DEFAULT_CASES, index=None):
    """全ケースを実行し (recall_at_5, passed, total, failures) を返す。"""
    cases = json.loads(Path(cases_path).expanduser().read_text(encoding="utf-8"))
    index = index or RecallIndex()
    passed = 0
    failures = []
    for case in cases:
        hits = index.search(case["query"], top=top)
        haystacks = [ch["path"] + "\n" + ch["text"] for ch in hits]
        if any(exp in h for exp in case["expect_any"] for h in haystacks):
            passed += 1
        else:
            failures.append({
                "query": case["query"],
                "expect_any": case["expect_any"],
                "top_paths": [ch["path"] for ch in hits],
            })
    total = len(cases)
    recall = passed / total if total else 0.0
    return recall, passed, total, failures


def main(argv=None):
    parser = argparse.ArgumentParser(description="Recall regression test (recall@5)")
    parser.add_argument("--index", default=str(DEFAULT_INDEX))
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--no-save", action="store_true",
                        help="do not overwrite the baseline file")
    parser.add_argument("--verbose", action="store_true",
                        help="list failed cases with their top paths")
    args = parser.parse_args(argv)

    index_path = Path(args.index).expanduser()
    cases_path = Path(args.cases).expanduser()
    baseline_path = Path(args.baseline).expanduser()
    if not index_path.exists():
        print(f"STATUS: FAILED index not found: {index_path}")
        return 1
    if not cases_path.exists():
        print(f"STATUS: FAILED cases not found: {cases_path}")
        return 1

    index = RecallIndex(index_path)
    recall, passed, total, failures = run_regression(
        top=args.top, cases_path=cases_path, index=index)

    prev = None
    if baseline_path.exists():
        try:
            prev = json.loads(baseline_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev = None

    print(f"STATUS: OK recall@{args.top} = {recall:.4f} ({passed}/{total}) "
          f"index_built_at={index.built_at} chunks={index.n_docs}")
    if prev and isinstance(prev.get("recall_at_5"), (int, float)):
        delta = recall - prev["recall_at_5"]
        print(f"previous: {prev['recall_at_5']:.4f} ({prev.get('passed')}/"
              f"{prev.get('cases')}, {prev.get('date')}) delta={delta:+.4f}")
    else:
        print("previous: none (first baseline)")
    if failures:
        print(f"failed cases ({len(failures)}):")
        for f in failures:
            print(f"  - {f['query']}  expect_any={f['expect_any']}")
            if args.verbose:
                for p in f["top_paths"]:
                    print(f"      {p}")

    if not args.no_save:
        payload = {
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
            "recall_at_5": round(recall, 4),
            "cases": total,
            "passed": passed,
        }
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = baseline_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False) + "\n",
                       encoding="utf-8")
        tmp.replace(baseline_path)
        print(f"baseline saved: {baseline_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
