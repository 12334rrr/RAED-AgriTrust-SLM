"""Measure the real corpus yield of the crawl round against R1/R4.

Reads data/interim/crawl-log.jsonl (written by scripts/crawl_sources.py),
runs every HTML snapshot through the production ingestion pipeline
(raed_agritrust.ingestion), and reports:

- fetch success matrix per host (honest failures, not dropped);
- real chunk counts from the production chunker (R1 yield), after exact
  text deduplication;
- pesticide x dose bearing chunks and quantified threshold chunks (R4 seeds);
- arithmetic gap to R1's 1,000,000-chunk target.

No network access here: measurement runs on the snapshots only.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from raed_agritrust.ingestion import chunk_html  # noqa: E402
from raed_agritrust.text import CjkBigramTokenizer  # noqa: E402

CRAWL_LOG = REPO / "data" / "interim" / "crawl-log.jsonl"

PESTICIDE = re.compile(
    r"农药|杀虫剂|杀菌剂|除草剂|杀螨|吡虫啉|多菌灵|草甘膦|敌敌畏|氧乐果|毒死蜱|阿维菌素"
    r"|百菌清|代森锰锌|三环唑|稻瘟灵|井冈霉素|辛硫磷|乐果|氯虫|甲维盐|虱螨脲|茚虫威"
)
DOSE = re.compile(
    r"剂量|用量|浓度|稀释|倍液|每亩|亩用|公顷|克/亩|毫升/亩|g/亩|ml/亩|有效成分|拌种|喷施|安全间隔"
)
QUANT_THRESHOLD = re.compile(
    r"(百丛|百株|百穗|病叶率|虫株率|病株率|虫口密度|头/百|头/丛|粒/亩)[^。；\n]{0,20}?\d"
)

R1_TARGET_CHUNKS = 1_000_000


def load_log(log_path: Path) -> list[dict]:
    return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=str(CRAWL_LOG))
    args = parser.parse_args()
    log_path = Path(args.log)

    entries = load_log(log_path)
    fetched = [e for e in entries if "url" in e]
    by_host: dict[str, Counter] = defaultdict(Counter)
    for e in fetched:
        by_host[e["host"]][e["status"]] += 1
    ok_total = sum(1 for e in fetched if e["status"] == "ok")
    snapshots = [e for e in fetched if e.get("snapshot")]
    print("== FETCH MATRIX ==")
    print(f"requests={len(fetched)} ok={ok_total} snapshotted={len(snapshots)}")
    for host, counts in sorted(by_host.items(), key=lambda kv: -sum(kv[1].values())):
        print(f"  {host}: {dict(counts)}")

    tokenizer = CjkBigramTokenizer()
    per_host_chunks: Counter = Counter()
    per_host_docs: Counter = Counter()
    total_chunks = 0
    dedup_chunks = 0
    total_text_chars = 0
    dose_chunks = 0
    threshold_chunks = 0
    empty_docs = 0
    chunk_fail = 0
    seen_text: set[str] = set()
    dose_examples: list[str] = []

    for entry in snapshots:
        path = REPO / entry["snapshot"]
        raw = path.read_bytes()
        html = raw.decode("utf-8", "replace")
        doc_id = Path(entry["snapshot"]).stem
        try:
            _, chunks = chunk_html(
                html, doc_id=doc_id, source_url=entry["url"], fetched_at=entry["ts"],
                tokenizer=tokenizer,
            )
        except Exception as exc:  # noqa: BLE001 - count it, don't die on one page
            chunk_fail += 1
            print(f"  chunking failed {doc_id}: {type(exc).__name__} {str(exc)[:80]}")
            continue
        host = entry["host"]
        per_host_docs[host] += 1
        per_host_chunks[host] += len(chunks)
        total_chunks += len(chunks)
        if not chunks:
            empty_docs += 1
        for chunk in chunks:
            total_text_chars += len(chunk.text)
            key = chunk.text.strip()
            if key not in seen_text:
                seen_text.add(key)
                dedup_chunks += 1
                if PESTICIDE.search(chunk.text) and DOSE.search(chunk.text):
                    dose_chunks += 1
                    if len(dose_examples) < 3:
                        dose_examples.append(chunk.text[:110].replace("\n", " "))
                elif QUANT_THRESHOLD.search(chunk.text):
                    threshold_chunks += 1

    print("\n== CHUNK YIELD (production ingestion) ==")
    print(f"docs_chunked={sum(per_host_docs.values())} docs_empty={empty_docs} chunk_failures={chunk_fail}")
    print(f"chunks_total={total_chunks} chunks_dedup={dedup_chunks}")
    print(f"corpus_chars={total_text_chars}")
    print("top hosts by chunks:")
    for host, n in per_host_chunks.most_common(12):
        print(f"  {host}: {n} chunks / {per_host_docs[host]} docs")
    print(f"dose_bearing_chunks={dose_chunks} quantified_threshold_chunks={threshold_chunks}")
    for example in dose_examples:
        print("  dose example:", example)

    docs = max(1, sum(per_host_docs.values()))
    mean_chunks = total_chunks / docs
    pages_for_r1 = int(R1_TARGET_CHUNKS / max(mean_chunks, 0.1))
    print("\n== GAP ==")
    print(f"R1: have {dedup_chunks} dedup chunks measured. target {R1_TARGET_CHUNKS}. "
          f"at {mean_chunks:.1f} chunks/page => ~{pages_for_r1} pages by page-fetching alone.")
    print(f"R4 numeric_unit seeds: {dose_chunks}; threshold chunks: {threshold_chunks}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
