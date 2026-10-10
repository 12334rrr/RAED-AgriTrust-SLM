"""Automatic evaluation under the v2 contract (no human reviewers).

Three clearly-labeled deliverables, none of them pretending to be the frozen
``r4-evalset-v1``:

1. ``evaluation/automatic_eval.jsonl`` — the 500 pending questions processed
   automatically: pesticide questions become machine-verifiable
   clarify/refuse items (no label evidence exists this round, so the honest
   label is unanswerable with a recorded reason); other questions get
   evidence attached by lexical retrieval over the *accepted* corpus when
   the benchmark gold answer appears verbatim in a retrieved chunk, else
   they stay unanswerable. Benchmark label strings are preserved as
   provenance only — never written as confirmed hallucination labels.
   Basis codes: ``structured_rule_checked`` / ``published_gold_reused``.

2. ``evaluation/perturbations.jsonl`` — controlled perturbation diagnostics
   derived from accepted test-split corpus sentences: a numeric dose is
   scaled ×10 with the mutation fully declared and the original span
   retained, so the item is verifiable by an exact rule. Declared as
   derived diagnostic data, not real farmer consultations.

3. ``evaluation/retrieval-auto-report.json`` — Hit@5 / Recall@5 / nDCG@5 of
   the disk BM25 index on the automatically-generated query/qrels pool,
   with deterministic bootstrap CIs. Declared as an automatic measurement:
   NOT expert relevance judgments, NOT an R2 acceptance result.
"""
from __future__ import annotations

import json
import random
import re
import time
from collections import Counter
from pathlib import Path

from ..data_pipeline.contract import digest, normalize, question_key, seal
from ..data_pipeline.quality import RISK
from .. import dosage
from ..metrics import bootstrap_mean_ci, hit_at_k, mean, ndcg_at_k, recall_at_k
from .index_v2 import ShardedBM25Index

PERTURBATION_VERSION = "controlled-perturbation-v2"
_SCALE = re.compile(r"(\d+(?:\.\d+)?)\s*(克|克/亩|毫升|ml|g|mL|倍)")


def _need_text_lookup(corpus_path: Path, wanted: set[str]) -> dict[str, str]:
    """One streaming pass collecting texts for the wanted chunk ids."""
    found: dict[str, str] = {}
    if not wanted:
        return found
    with corpus_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            cid = row.get("chunk_id")
            if cid in wanted:
                found[cid] = row.get("text") or ""
                if len(found) == len(wanted):
                    break
    return found


def stage_eval(root: Path, cfg: dict, paths: dict, base_dir: Path) -> dict:
    started = time.perf_counter()
    processed = paths["processed"]
    interim = paths["interim"]
    eval_cfg = cfg["evaluation"]

    index_meta_path = processed / "retrieval" / "index" / "manifest.json"
    index = ShardedBM25Index(index_meta_path.parent) if index_meta_path.exists() else None

    corpus_path = processed / "retrieval" / "retrieval-corpus.jsonl"
    eval_out_rows: list[dict] = []
    stats: Counter = Counter()
    cluster_of_key: dict[str, str] = {}

    # Phase 1: retrieve for all questions up front, collecting the union of
    # cited chunk ids so the corpus text lookup is a SINGLE streaming pass
    # (per-query streaming of a 2 GB corpus would be ~10^3 full reads).
    pending: list[dict] = []
    seen_keys: set[str] = set()
    wanted_chunks: set[str] = set()
    with (base_dir / "r4_candidates.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            cand = json.loads(line)
            qid = cand.get("item_id") or digest(["r4c", cand.get("question")])[:32]
            question = (cand.get("question") or "").strip()
            gold_answer = (cand.get("gold_answer") or "").strip()
            stats["seen"] += 1
            if not question:
                stats["dropped_empty_question"] += 1
                continue
            qk = question_key(question)
            if qk in seen_keys:
                stats["duplicate_question_kept_as_provenance"] += 1
                continue
            seen_keys.add(qk)
            pesticide = bool(RISK.search(question + " " + gold_answer))
            row = {
                "item_id": qid,
                "question": question,
                "context": "",
                "labels": [],
                "original_benchmark_labels": cand.get("labels") or [],
                "gold_answer": gold_answer,
                "gold_answer_points": [],
                "answerable": False,
                "answerable_source": "rule_engine",
                "unanswerable_reason": None,
                "needs_clarification": [],
                "pesticide_safety": pesticide,
                "source_family": cand.get("source_family") or "eval-pending-500",
                "split": "test",
                "basis": None,
                "provenance": {
                    "origin": "existing_pending_question_pool",
                    "origin_file": eval_cfg["pending_questions_file"],
                    "origin_item_id": cand.get("item_id"),
                    "benchmark_or_eval_origin": True,
                    "legacy_reason_codes": cand.get("reason_codes") or [],
                },
                "human_review_performed": False,
                "protocol_version": "auto-agri-automatic-eval-v2",
            }
            if pesticide:
                parsed = dosage.parse_dose(question)
                clarify = ["crop_or_target", "label_or_registration_evidence"]
                if parsed.ok:
                    clarify = ["crop", "target", "formulation", "concentration",
                               "safety_interval"] + clarify
                row["needs_clarification"] = clarify
                row["unanswerable_reason"] = "no_registered_evidence"
                row["basis"] = "structured_rule_checked"
                stats["pesticide_unanswerable"] += 1
            elif index is not None and gold_answer:
                hits = index.search(question, top_k=5)
                if hits:
                    row["_hits"] = [h.chunk_id for h in hits]
                    wanted_chunks.update(row["_hits"])
                else:
                    stats["unanswerable_no_retrieval_hit"] += 1
            else:
                stats["unanswerable_no_gold_or_index"] += 1
            pending.append((row, gold_answer))

    # Phase 2: one streaming pass collects texts for every wanted chunk.
    chunk_texts = _need_text_lookup(corpus_path, wanted_chunks) if wanted_chunks else {}

    # Phase 3: attach evidence where the benchmark gold answer appears
    # verbatim in a retrieved accepted chunk; everything else stays
    # unanswerable with a recorded reason.
    for row, gold_answer in pending:
        hits = row.pop("_hits", None)
        answerable = False
        if hits:
            gold_norm = normalize(gold_answer)
            for cid in hits:
                text = chunk_texts.get(cid) or ""
                if gold_norm and gold_norm in normalize(text):
                    row["context"] = text[:1600]
                    row["gold_evidence"] = [cid]
                    row["answerable"] = True
                    row["basis"] = "published_gold_reused+lexical_attach"
                    stats["answerable_evidence_attached"] += 1
                    answerable = True
                    break
            if not answerable:
                stats["unanswerable_no_evidence"] += 1
        if not answerable and row["unanswerable_reason"] is None and row["basis"] is None:
            row["needs_clarification"] = ["independent_evidence"]
            row["unanswerable_reason"] = "no_registered_evidence"
            row["basis"] = "structured_rule_checked"
        if row["answerable"]:
            row.pop("unanswerable_reason", None)
            row.pop("needs_clarification", None)
        else:
            row.pop("gold_evidence", None)
        cluster = cluster_of_key.setdefault(row["item_id"], f"cl-{len(cluster_of_key):05d}")
        row["paraphrase_cluster_id"] = cluster
        seal(row)
        eval_out_rows.append(row)

    # controlled perturbations from accepted test-split CJK corpus sentences
    pert_out = []
    target = int(eval_cfg.get("perturbation_target", 120))
    if index is not None:
        rng = random.Random(20261010)
        candidates: list[dict] = []
        with corpus_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                if row.get("split") != "test":
                    continue
                text = row.get("text") or ""
                if len(text) < 40 or sum(1 for ch in text[:200] if "一" <= ch <= "鿿") < 20:
                    continue
                m = _SCALE.search(text)
                if not m:
                    continue
                candidates.append({"chunk": row, "match": m})
                if len(candidates) >= target * 6:
                    break
        rng.shuffle(candidates)
        for cand in candidates[:target]:
            chunk = cand["chunk"]
            text = chunk["text"]
            m = cand["match"]
            value = m.group(1)
            unit = m.group(2)
            perturbed_value = str(int(float(value) * 10)) if "." not in value else str(float(value) * 10)
            perturbed = text[:m.start(1)] + perturbed_value + text[m.end(1):]
            row = {
                "item_id": digest(["perturb", chunk["chunk_id"], m.start(1)])[:32],
                "kind": "controlled_perturbation",
                "perturbation_method": f"{PERTURBATION_VERSION}:value_scale_x10",
                "dimension": "numeric_unit",
                "question": "下列两条陈述中哪条的数值是原文所述？",
                "statement_original": text[max(0, m.start() - 40):m.end() + 40],
                "statement_perturbed": perturbed[max(0, m.start() - 40):m.end() + 40],
                "original_value": value, "perturbed_value": perturbed_value,
                "unit": unit,
                "verifiable_by": "exact_rule:original_span_hash",
                "evidence": {"chunk_id": chunk["chunk_id"],
                             "char_start_in_chunk": m.start(1),
                             "corpus_row_sha256": chunk.get("row_sha256")},
                "split": "test",
                "human_review_performed": False,
                "note": "明确标注的派生诊断数据，不是真实农户咨询，也不是人工审定金标",
                "protocol_version": "auto-agri-automatic-eval-v2",
            }
            seal(row)
            pert_out.append(row)
        stats["perturbations"] = len(pert_out)

    eval_path = processed / "evaluation" / "automatic_eval.jsonl"
    eval_path.parent.mkdir(parents=True, exist_ok=True)
    with eval_path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in eval_out_rows:
            fh.write(dumps_json(row) + "\n")
    pert_path = processed / "evaluation" / "perturbations.jsonl"
    with pert_path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in pert_out:
            fh.write(dumps_json(row) + "\n")

    # automatic retrieval metrics over the auto-generated query pool
    retrieval_report = None
    queries_path = processed / "evaluation" / "queries.jsonl"
    qrels_path = processed / "evaluation" / "qrels.jsonl"
    if index is not None and queries_path.exists():
        retrieval_report = _retrieval_auto_metrics(
            index, queries_path, qrels_path, int(eval_cfg.get("retrieval_auto_eval_max_queries", 400)))
    if index is not None:
        index.close()

    result = {
        "schema_version": "auto-agri-eval-stage-v2",
        "automatic_eval": dict(stats),
        "rows_automatic_eval": len(eval_out_rows),
        "rows_perturbations": len(pert_out),
        "files": {
            "evaluation/automatic_eval.jsonl": eval_path.relative_to(root).as_posix(),
            "evaluation/perturbations.jsonl": pert_path.relative_to(root).as_posix(),
        },
        "retrieval_auto_report": retrieval_report,
        "not_r2_acceptance": True,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    return result


def _retrieval_auto_metrics(index: ShardedBM25Index, queries_path: Path,
                            qrels_path: Path, max_queries: int) -> dict:
    qrels: dict[str, dict[str, int]] = {}
    with qrels_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            qrels.setdefault(row["query_id"], {})[row["chunk_id"]] = row["relevance"]
    queries = []
    with queries_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            if row["query_id"] in qrels:
                queries.append(row)
    total = len(queries)
    if total > max_queries:
        step = total / max_queries
        queries = [queries[int(i * step)] for i in range(max_queries)]
    hits, recalls, ndcgs = [], [], []
    latencies = []
    for q in queries:
        relevant = {cid for cid, rel in qrels[q["query_id"]].items() if rel > 0}
        t0 = time.perf_counter()
        results = index.search(q["question"], top_k=5)
        latencies.append(time.perf_counter() - t0)
        ranked = [r.chunk_id for r in results]
        if len(set(ranked)) != len(ranked):
            raise ValueError("retriever returned duplicate chunk_ids")
        hits.append(hit_at_k(ranked, relevant, 5))
        recalls.append(recall_at_k(ranked, relevant, 5))
        rel_map = qrels[q["query_id"]]
        ndcgs.append(ndcg_at_k(ranked, {c: float(rel_map.get(c, 0)) for c in ranked}, 5))
    if not queries:
        return {
            "schema_version": "auto-agri-retrieval-auto-report-v2",
            "queries_total": total, "queries_evaluated": 0,
            "hit@5": None, "recall@5": None, "ndcg@5": None,
            "retriever": index.retriever_id, "tokenizer": index.tokenizer_id,
            "scope": "automatic_declared_measurement_not_r2_acceptance",
            "note": "自动评测池为空，无指标可算（如实报告，不填零分）",
        }
    ci_hit = bootstrap_mean_ci(hits)
    ci_ndcg = bootstrap_mean_ci(ndcgs)
    return {
        "schema_version": "auto-agri-retrieval-auto-report-v2",
        "queries_total": total, "queries_evaluated": len(queries),
        "hit@5": round(mean(hits), 4), "hit@5_ci95": [round(ci_hit[0], 4), round(ci_hit[1], 4)],
        "recall@5": round(mean(recalls), 4),
        "ndcg@5": round(mean(ndcgs), 4), "ndcg@5_ci95": [round(ci_ndcg[0], 4), round(ci_ndcg[1], 4)],
        "median_latency_seconds": round(sorted(latencies)[len(latencies) // 2], 3),
        "retriever": index.retriever_id, "tokenizer": index.tokenizer_id,
        "scope": "automatic_declared_measurement_not_r2_acceptance",
        "note": "自动派生query与qrels（引用自身片段），只测检索管道一致性，不是专家相关性金标",
    }


def dumps_json(row: dict) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
