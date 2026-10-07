"""Build a BM25 retrieval index over knowledge_base.jsonl + eval support.

BM25Index (repo module) is an in-memory Okapi baseline "sized for pilot
collections" — constructing it over the full ~1M-row KB in pure Python is
prohibitively slow, so this script builds over a bounded, prioritized subset:

1. all eval support entries (needed to score eval positives),
2. all pesticide/dose-flagged chunks (R4 safety retrieval),
3. the first --limit remaining KB rows (default 100,000).

Dense (BGE-M3 via SiliconFlow) is OPTIONAL and network-gated
(--allow-network) with its own --dense-limit sample, because full-corpus
embedding belongs to the WSL2/48GB deployment stage (infra/).
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from raed_agritrust.retrieval import BM25Index  # noqa: E402
from raed_agritrust.text import CjkBigramTokenizer  # noqa: E402

KB = REPO / "data" / "kb" / "knowledge_base.jsonl"
SUPPORT = REPO / "data" / "eval" / "eval_support.jsonl"
OUT_DIR = REPO / "data" / "kb"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100_000,
                        help="max plain KB rows in the BM25 index (support+dose always included)")
    parser.add_argument("--allow-network", action="store_true",
                        help="REQUIRED for the dense (SiliconFlow) sample index")
    parser.add_argument("--dense-limit", type=int, default=5000)
    args = parser.parse_args()

    support_rows: list[dict] = []
    if SUPPORT.exists():
        support_rows = [json.loads(l) for l in SUPPORT.read_text(encoding="utf-8").splitlines() if l.strip()]
    support_ids = {r["id"] for r in support_rows}

    dose_rows: list[dict] = []
    plain_rows: list[dict] = []
    if KB.exists():
        with KB.open("r", encoding="utf-8") as handle:  # stream: multi-GB file
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                if row["id"] in support_ids:
                    continue
                if row.get("is_pesticide_dose"):
                    dose_rows.append(row)
                elif len(plain_rows) < args.limit:
                    plain_rows.append(row)
                if len(plain_rows) >= args.limit and len(dose_rows) >= 2000:
                    break  # quotas met; no need to scan the remaining GBs
    rows = support_rows + dose_rows + plain_rows
    seen_ids: set[str] = set()
    deduped: list[dict] = []
    for row in rows:
        if row["id"] in seen_ids:
            continue
        seen_ids.add(row["id"])
        deduped.append(row)
    rows = deduped
    print(f"index rows: support={len(support_rows)} dose={len(dose_rows)} "
          f"plain={len(plain_rows)} total={len(rows)}", flush=True)

    tokenizer = CjkBigramTokenizer()
    index = BM25Index(
        documents=[(r["id"], r["text"]) for r in rows],
        tokenizer=tokenizer,
    )
    with (OUT_DIR / "bm25-index.pkl").open("wb") as handle:
        pickle.dump(index, handle)
    print(f"BM25 index built over {len(index)} rows -> {OUT_DIR / 'bm25-index.pkl'}", flush=True)

    if args.allow_network:
        from raed_agritrust.providers import SiliconFlowEmbedder, load_env

        env = load_env(REPO / ".env")
        embedder = SiliconFlowEmbedder(
            api_key=env["SILICONFLOW_API_KEY"], base_url=env["SILICONFLOW_BASE_URL"],
            model=env["SILICONFLOW_EMBEDDING_MODEL"],
        )
        sample = rows[: args.dense_limit]
        vectors = embedder.encode([r["text"] for r in sample])
        with (OUT_DIR / "dense-vectors-sample.pkl").open("wb") as handle:
            pickle.dump({"ids": [r["id"] for r in sample], "vectors": vectors}, handle)
        print(f"dense sample index: {len(sample)} x {len(vectors[0])}d", flush=True)
    else:
        print("dense index skipped (add --allow-network; see module docstring)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
