"""Measure what the fetched snapshots yield against R1/R4, and print the gap.

Reads the fetch log written by fetch_discovered_sources.py, runs every HTML
snapshot through the production ingestion pipeline (raed_agritrust.ingestion),
and reports:

- fetch success matrix per host (honest failures, not dropped);
- real chunk counts from the production chunker (R1 yield);
- how many chunks carry pesticide x dose statements (R4 numeric_unit seeds);
- the arithmetic gap to R1's 1,000,000-chunk target and R4's item quotas.

No network access here: measurement runs on the snapshots only.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from raed_agritrust.ingestion import chunk_html  # noqa: E402
from raed_agritrust.text import CjkBigramTokenizer  # noqa: E402

FETCH_LOG = REPO / "data" / "interim" / "fetch-log.jsonl"
LEDGER = REPO / "data" / "manifests" / "sources.discovered-2026-10-06.json"

PESTICIDE = re.compile(
    r"农药|杀虫剂|杀菌剂|除草剂|杀螨|吡虫啉|多菌灵|草甘膦|敌敌畏|氧乐果|毒死蜱|阿维菌素"
    r"|百菌清|代森锰锌|三环唑|稻瘟灵|井冈霉素|辛硫磷|乐果|氯虫|甲维盐|虱螨脲|茚虫威"
)
DOSE = re.compile(
    r"剂量|用量|浓度|稀释|倍液|每亩|亩用|公顷|克/亩|毫升/亩|g/亩|ml/亩|有效成分|拌种|喷施|安全间隔"
)
# Quantified control thresholds like 百丛1000头 or 病叶率0.5% — the measurable
# form of the forecast bullets round 1 flagged as R4-grade material.
QUANT_THRESHOLD = re.compile(
    r"(百丛|百株|百穗|病叶率|虫株率|病株率|虫口密度|头/百|头/丛|粒/亩)[^。；\n]{0,20}?\d"
)

R1_TARGET_CHUNKS = 1_000_000


def load_fetch_log() -> list[dict]:
    return [json.loads(line) for line in FETCH_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    entries = load_fetch_log()
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    doc_type_of = {r["source_id"]: r.get("document_type") for r in ledger["records"]}

    # --- fetch success matrix -------------------------------------------------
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
    failures = [e for e in fetched if e["status"] not in ("ok",)]
    print("failure notes (first 8):")
    for e in failures[:8]:
        print(f"  {e['status']} {e['note'][:70]} {e['url'][:80]}")

    discovery_events = [e for e in entries if e.get("event") in ("discovered_links", "budget_exhausted")]
    for e in discovery_events:
        print("discovery:", json.dumps(e, ensure_ascii=False)[:160])

    # --- chunk the snapshots with the production pipeline ---------------------
    tokenizer = CjkBigramTokenizer()
    per_type_chunks: Counter = Counter()
    per_type_docs: Counter = Counter()
    total_chunks = 0
    total_text_chars = 0
    dose_chunks = 0
    threshold_chunks = 0
    empty_docs = 0
    chunk_examples: list[str] = []

    for entry in snapshots:
        path = REPO / entry["snapshot"]
        html = path.read_text(encoding="utf-8", errors="replace")
        doc_id = Path(entry["snapshot"]).stem
        try:
            _, chunks = chunk_html(
                html, doc_id=doc_id, source_url=entry["url"], fetched_at=entry["ts"],
                tokenizer=tokenizer,
            )
        except Exception as exc:  # noqa: BLE001 - count it, don't die on one page
            print(f"  chunking failed {doc_id}: {type(exc).__name__} {str(exc)[:80]}")
            continue
        dtype = doc_type_of.get(entry.get("source_id"), "discovered_page")
        per_type_docs[dtype] += 1
        per_type_chunks[dtype] += len(chunks)
        total_chunks += len(chunks)
        if not chunks:
            empty_docs += 1
        for chunk in chunks:
            total_text_chars += len(chunk.text)
            if PESTICIDE.search(chunk.text) and DOSE.search(chunk.text):
                dose_chunks += 1
            elif QUANT_THRESHOLD.search(chunk.text):
                threshold_chunks += 1
            if len(chunk_examples) < 3 and PESTICIDE.search(chunk.text) and DOSE.search(chunk.text):
                chunk_examples.append(chunk.text[:120].replace("\n", " "))

    print("\n== CHUNK YIELD (production ingestion) ==")
    print(f"docs_chunked={sum(per_type_docs.values())} docs_empty={empty_docs}")
    print(f"chunks_total={total_chunks} mean_per_doc="
          f"{round(total_chunks / max(1, sum(per_type_docs.values())), 1)}")
    print(f"corpus_chars={total_text_chars}")
    print("per document_type:", {k: {"docs": per_type_docs[k], "chunks": per_type_chunks[k]}
                                 for k in per_type_docs})
    print(f"dose_bearing_chunks={dose_chunks} quantified_threshold_chunks={threshold_chunks}")
    for example in chunk_examples:
        print("  dose example:", example)

    # --- gap arithmetic ------------------------------------------------------
    docs = max(1, sum(per_type_docs.values()))
    mean_chunks = total_chunks / docs
    pages_for_r1 = int(R1_TARGET_CHUNKS / max(mean_chunks, 0.1))
    print("\n== GAP ==")
    print(f"R1: have {total_chunks} chunks measured. target {R1_TARGET_CHUNKS}. "
          f"gap {R1_TARGET_CHUNKS - total_chunks}. at {mean_chunks:.1f} chunks/page "
          f"=> ~{pages_for_r1} pages needed by page-fetching alone.")
    print(f"R4 numeric_unit seeds available now (dose-bearing chunks): {dose_chunks}; "
          f"quantified-threshold chunks: {threshold_chunks}; quota needs 150 numeric_unit items, "
          f"100 pesticide items.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
