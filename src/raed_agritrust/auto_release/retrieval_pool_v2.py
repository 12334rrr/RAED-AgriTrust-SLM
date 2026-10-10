"""Expand the retrieval evaluation pool with dataset-question query/qrels.

The frozen ``retrieval-eval-v1`` protocol requires: queries in the test
split, qrels pointing at test-split corpus chunks, one split per document.
The honest, non-expert gold we can build at scale is: REAL consultation-style
questions from the licensed Mxode corpus (CC BY-SA 4.0) whose test-split
chunk verifiably contains the gold answer — relevance is by construction
(the chunk is the answer's source), declared as an automatic construction,
never as an expert judgment. This replaces the previous 68-query pool whose
generated question templates added noise.

Outputs: rewritten ``evaluation/queries.jsonl`` / ``qrels.jsonl`` plus a
recomputed automatic retrieval report.
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter
from pathlib import Path

from ..data_pipeline.contract import digest, question_key
from .index_v2 import ShardedBM25Index
from .eval_v2 import _retrieval_auto_metrics

SCHEMA_QUERIES = "auto-agri-retrieval-queries-v2"
SCHEMA_QRELS = "auto-agri-retrieval-qrels-v2"


def _corpus_rid_chunk_map(chunks_path: Path) -> dict[str, str]:
    """One streaming pass over corpus/chunks.jsonl: record_id -> chunk_id."""
    mapping: dict[str, str] = {}
    with chunks_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            mapping[row["record_id"]] = row["chunk_id"]
    return mapping


def build_pool(root: Path, cfg: dict, paths: dict, base_dir: Path,
               target: int = 800) -> dict:
    from .passes import fresh_writer
    started = time.perf_counter()
    processed = paths["processed"]
    elig = sqlite3.connect(
        f"file:{(paths['interim'] / 'elig-v2.sqlite').as_posix()}?mode=ro", uri=True)

    rid_chunk = _corpus_rid_chunk_map(processed / "corpus" / "chunks.jsonl")
    eval_keys: set[str] = set()
    with (base_dir / "r4_candidates.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                eval_keys.add(question_key(json.loads(line).get("question") or ""))

    queries_out = fresh_writer(processed, "evaluation/queries.jsonl",
                               cfg["execution"]["export_shard_rows"])
    qrels_out = fresh_writer(processed, "evaluation/qrels.jsonl",
                             cfg["execution"]["export_shard_rows"])
    stats: Counter = Counter()
    seen: set[str] = set()
    n = 0
    for line in (base_dir / "ordinary_qa_candidates.jsonl").open("r", encoding="utf-8"):
        if n >= target:
            break
        qa = json.loads(line)
        if qa.get("benchmark_or_eval_origin"):
            continue
        if qa.get("split") != "test":
            continue
        rid = qa["record_id"]
        chunk_id = rid_chunk.get(rid)
        if not chunk_id:
            stats["no_corpus_chunk"] += 1
            continue
        hit = elig.execute("SELECT dataset, sid, ok FROM e WHERE rid=?", (rid,)).fetchone()
        if not hit or hit[2][1] != "1":
            stats["not_index_eligible"] += 1
            continue
        question = (qa.get("question") or "").strip()
        answer = (qa.get("answer") or "").strip()
        if not question or not answer:
            stats["empty_field"] += 1
            continue
        if not (6 <= len(question) <= 120):
            stats["question_length"] += 1
            continue
        qk = question_key(question)
        if not qk or qk in seen or qk in eval_keys:
            stats["duplicate_or_leak"] += 1
            continue
        seen.add(qk)
        qid = f"auto-mx-{digest([rid])[:24]}"
        queries_out.write({
            "query_id": qid, "question": question, "answerable": True,
            "split": "test", "qa_class": "dataset_question",
            "origin": "mxode_test_split_question",
            "dataset": hit[0], "schema_version": SCHEMA_QUERIES,
        })
        qrels_out.write({
            "query_id": qid, "chunk_id": chunk_id, "relevance": 2,
            "basis": "answer_source_chunk_by_construction_auto",
            "schema_version": SCHEMA_QRELS,
        })
        n += 1
        stats["accepted"] += 1
    q_stats = queries_out.close()
    r_stats = qrels_out.close()
    elig.close()

    # recompute the automatic retrieval metrics over the new pool
    retrieval_report = None
    index_dir = processed / "retrieval" / "index"
    if (index_dir / "manifest.json").exists():
        index = ShardedBM25Index(index_dir)
        try:
            retrieval_report = _retrieval_auto_metrics(
                index, processed / "evaluation" / "queries.jsonl",
                processed / "evaluation" / "qrels.jsonl",
                int(cfg["evaluation"].get("retrieval_auto_eval_max_queries", 400)))
        finally:
            index.close()

    return {
        "schema_version": "auto-agri-retrieval-pool-v2",
        "queries": n,
        "stats": dict(stats),
        "files": {"evaluation/queries.jsonl": q_stats,
                  "evaluation/qrels.jsonl": r_stats},
        "retrieval_auto_report": retrieval_report,
        "scope": "automatic_declared_measurement_not_r2_acceptance",
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
