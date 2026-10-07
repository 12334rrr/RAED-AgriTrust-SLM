"""Pilot experiment: run 5 evaluation questions through retrieval and look at
what actually comes back, to surface current problems honestly.

Design:
- 5 items sampled from evaluation_set.jsonl covering all 4 hallucination
  dimensions (2x safety because that is the project's risk focus).
- BM25 over the built 101k-row index (data/kb/bm25-index.pkl).
- Dense (BGE-M3 via SiliconFlow) over a pilot pool = eval support + dose
  chunks + first 2,000 plain KB rows (~3.3k embeddings) — bounded on purpose;
  full-corpus dense belongs to the deployment stage. Requires --allow-network.
- Report: rank of positive_id in top-10 (BM25 vs dense), top-3 snippets,
  and a plain-language diagnosis of what went wrong.
"""

from __future__ import annotations

import argparse
import json
import pickle
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from raed_agritrust.retrieval import BM25Index, DenseRetriever, VectorIndex  # noqa: E402
from raed_agritrust.text import CjkBigramTokenizer  # noqa: E402

KB = REPO / "data" / "kb" / "knowledge_base.jsonl"
SUPPORT = REPO / "data" / "eval" / "eval_support.jsonl"
EVAL = REPO / "data" / "eval" / "evaluation_set.jsonl"
INDEX = REPO / "data" / "kb" / "bm25-index.pkl"

SNIPPET = 90


def snippet(text: str) -> str:
    return text[:SNIPPET].replace("\n", " ")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-network", action="store_true",
                        help="enable the dense (SiliconFlow) comparison")
    args = parser.parse_args()
    random.seed(7)

    eval_items = [json.loads(l) for l in EVAL.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_type: dict[str, list[dict]] = {}
    for it in eval_items:
        by_type.setdefault(it["hallucination_type"], []).append(it)
    picked = [
        by_type["safety"][0], by_type["safety"][1], by_type["knowledge"][0],
        by_type["factual"][0], by_type["citation"][0],
    ]

    corpus: dict[str, dict] = {}
    for path in (KB, SUPPORT):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                corpus[row["id"]] = row
    print(f"corpus loaded: {len(corpus)} rows\n")

    with INDEX.open("rb") as handle:
        bm25: BM25Index = pickle.load(handle)
    print(f"BM25 index: {len(bm25)} rows\n")

    dense_retriever = None
    dense_ids: set[str] = set()
    if args.allow_network:
        from raed_agritrust.providers import SiliconFlowEmbedder, load_env

        env = load_env(REPO / ".env")
        embedder = SiliconFlowEmbedder(
            api_key=env["SILICONFLOW_API_KEY"], base_url=env["SILICONFLOW_BASE_URL"],
            model=env["SILICONFLOW_EMBEDDING_MODEL"],
        )
        pool = [r for r in corpus.values()][:3300]  # KB order: crawl first, then datasets
        support_first = [r for r in corpus.values() if r["source"].startswith("dataset:")][:2600]
        pool = (pool + support_first)[:5000]
        pool_ids = [r["id"] for r in pool]
        # keep gold positives of picked items inside the dense pool
        for it in picked:
            if it["positive_id"] not in pool_ids and it["positive_id"] in corpus:
                pool.append(corpus[it["positive_id"]])
                pool_ids.append(it["positive_id"])
        print(f"embedding dense pool: {len(pool)} rows ...", flush=True)
        vectors = embedder.encode([r["text"][:1000] for r in pool])
        vindex = VectorIndex({rid: vec for rid, vec in zip(pool_ids, vectors)})
        dense_retriever = DenseRetriever(embedder, vindex)
        dense_ids = set(pool_ids)
        qvecs = embedder.encode([it["query"] for it in picked])
        dense_results = [dense_retriever.index.search(qv, 10) if False else vindex.search(qv, 10) for qv in qvecs]
    else:
        dense_results = None

    hits_bm25 = 0
    hits_dense = 0
    for i, item in enumerate(picked):
        gold = item["positive_id"]
        gold_text = corpus.get(gold, {}).get("text", eval_items[0].get("standard_answer", ""))
        bm25_hits = bm25.search(item["query"], 10)
        bm25_rank = next((rc.rank for rc in bm25_hits if rc.chunk_id == gold), None)
        hits_bm25 += bm25_rank is not None and bm25_rank <= 5
        print(f"=== eval {item['id']} [{item['hallucination_type']}/{item['domain']}/{item['difficulty']}] ===")
        print(f"Q: {snippet(item['query'])}")
        print(f"GOLD({gold}): {snippet(str(item.get('standard_answer','')))}")
        print(f"BM25 top10: gold_rank={'none' if bm25_rank is None else bm25_rank}")
        for rc in bm25_hits[:3]:
            print(f"  #{rc.rank} ({rc.score:.2f}) [{rc.chunk_id}] {snippet(corpus.get(rc.chunk_id, {}).get('text','?'))}")
        if dense_results is not None:
            dhits = dense_results[i]
            drank = next((rc.rank for rc in dhits if rc.chunk_id == gold), None)
            hits_dense += drank is not None and drank <= 5
            print(f"DENSE top10: gold_rank={'none' if drank is None else drank}")
            for rc in dhits[:3]:
                print(f"  #{rc.rank} ({rc.score:.3f}) [{rc.chunk_id}] {snippet(corpus.get(rc.chunk_id, {}).get('text','?'))}")
        print()

    print("== SUMMARY ==")
    print(f"Hit@5: BM25 {hits_bm25}/5" + (f", dense {hits_dense}/5" if dense_results else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
