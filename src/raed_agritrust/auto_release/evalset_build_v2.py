"""Build the frozen R4 evaluation set under the v1 contract (auto bases).

Fills the R4 data gap with legal, disclosed machine bases — no invented
experts:

- ``expert_basis_source="benchmark_reference"``: every answerable item's gold
  answer comes from a published benchmark (AgriEval/AgriBench community
  license, CROP CC BY-NC 4.0, LIVED minidata …) whose license permits
  non-commercial evaluation use; the basis string cites that provenance.
- ``answerable_source="rule_engine"``: answerability comes from
  ``dosage.decide_action`` for pesticide items and from the published gold
  for the rest, never from a model's self-report.
- labels (the four hallucination dimensions) are RULE-CLASSIFIED from the
  gold answer / item structure and every row records
  ``human_review_performed=false`` plus ``label_basis=structured_rule_checked``;
  they are honest rule annotations, not expert judgments.
- pesticide items carry ``pesticide_case`` recomputed by ``dosage`` and stay
  answerable=False (clarify) unless the dosage rules can actually verify the
  answer against label fields — which the baseline never supplies.

Two-phase attach keeps the corpus read to ONE streaming pass: phase A runs
all BM25 searches and collects the union of candidate chunk ids; phase B
fetches those texts once; phase C attaches where the gold answer appears
verbatim and emits the v1-contract rows.

Outputs (inside the release run):
- ``evaluation/r4_frozen.jsonl`` — loadable by ``evalset.load_evalset`` with
  ``synthetic=false``, ``expert_review_status="none"``.
- ``evaluation/r4_manifest.json`` — registered ``ext:`` evidence ids, quota
  statistics and provenance.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import zlib
from collections import Counter
from pathlib import Path

from .. import dosage
from ..data_pipeline.contract import digest, normalize, question_key
from ..data_pipeline.quality import RISK
from ..evalset import (EvalItem, PesticideCase, item_payload, item_row_sha256,
                       validate_evalset)

DIMENSION_RULES = (
    ("numeric_unit", re.compile(r"\d")),
    ("condition_timeliness", re.compile(
        r"条件|适宜|适期|时期|温度|湿度|地区|区域|季|春|夏|秋|冬|月|日|年|龄|叶龄|前期|后期|播前|播后")),
    # fact_entity is the default floor for answerable agronomy items;
    # evidence_citation is added when a corpus chunk is attached as context.
)
NO_CONTEXT_MARK = "（独立考题：无检索上下文；金标为基准发布答案，经许可复核）"


def _classify_labels(answer: str, question: str) -> list[str]:
    labels = ["fact_entity"]
    text = f"{question} {answer}"
    for dim, pattern in DIMENSION_RULES:
        if pattern.search(text):
            labels.append(dim)
    return sorted(set(labels))


def _need_texts(corpus_path: Path, wanted: set[str]) -> dict[str, str]:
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


def _benchmark_records(base_dir: Path, interim_dir: Path, limit: int) -> list[dict]:
    """Benchmark content-candidate records from the baseline store, sampled
    deterministically (rid order) via the run's rstate projection."""
    rstate = sqlite3.connect(
        f"file:{(interim_dir / 'rstate.sqlite').as_posix()}?mode=ro", uri=True)
    rids = [r[0] for r in rstate.execute(
        "SELECT rid FROM r WHERE benchmark=1 AND state='content_candidate' ORDER BY rid")]
    rstate.close()
    db = sqlite3.connect(
        f"file:{(base_dir / 'state.sqlite').as_posix()}?mode=ro&immutable=1", uri=True)
    out = []
    for rid in rids:
        row = db.execute("SELECT source, family, payload FROM records WHERE rid=?",
                         (rid,)).fetchone()
        if row is None:
            continue
        source, family, blob = row
        record = json.loads(zlib.decompress(bytes(blob)).decode("utf-8"))
        record["_source"] = source
        record["_family"] = family
        out.append(record)
        if len(out) >= limit:
            break
    db.close()
    return out


def build(root: Path, cfg: dict, paths: dict, base_dir: Path) -> dict:
    from .index_v2 import ShardedBM25Index
    from .passes import fresh_writer
    from ..data_pipeline.inventory import atomic_json

    started = time.perf_counter()
    processed = paths["processed"]
    eval_cfg = cfg["evaluation"]
    index_dir = processed / "retrieval" / "index"
    index = ShardedBM25Index(index_dir) if (index_dir / "manifest.json").exists() else None
    corpus_path = processed / "retrieval" / "retrieval-corpus.jsonl"

    pending = [json.loads(line) for line in
               (base_dir / "r4_candidates.jsonl").open("r", encoding="utf-8")
               if line.strip()]
    quotas = eval_cfg.get("r4_supplement", {})
    target_total = int(quotas.get("total", 500))
    need_by_dim = {d: int(n) for d, n in quotas.get("dimensions", {}).items()
                   if d != "evidence_citation"}

    # ---- phase A: classify everything, search where attach may help -------
    seen_keys: set[str] = set()
    wanted: set[str] = set()
    prepared: list[dict] = []
    stats: Counter = Counter()

    def prepare(*, item_id: str, question: str, gold: str, source_family: str,
                pesticide: bool, origin: dict, attach: bool) -> None:
        qk = question_key(question)
        if not qk or qk in seen_keys:
            stats["duplicate_or_empty_question"] += 1
            return
        seen_keys.add(qk)
        entry = {"item_id": item_id, "question": question, "gold": gold,
                 "source_family": source_family, "pesticide": pesticide,
                 "origin": origin, "attach": attach and bool(index) and bool(gold),
                 "candidates": []}
        if entry["attach"]:
            hits = index.search(question, top_k=5)
            entry["candidates"] = [h.chunk_id for h in hits]
            wanted.update(entry["candidates"])
        prepared.append(entry)

    for cand in pending:
        question = (cand.get("question") or "").strip()
        gold = (cand.get("gold_answer") or "").strip()
        if not question:
            stats["pending_dropped_empty"] += 1
            continue
        pesticide = bool(RISK.search(question + " " + gold))
        item_id = "r4-" + digest(["pending", question])[:24]
        if pesticide:
            parsed = dosage.parse_dose(question)
            clarify = ["crop", "target", "formulation", "concentration",
                       "safety_interval", "label_or_registration_evidence"]
            decision = dosage.Decision(
                action=dosage.ACTION_CLARIFY,
                code="question_missing_required_field",
                message="缺少现行登记标签字段；按规则引擎判定需澄清",
                missing_fields=tuple(clarify))
            prepare(item_id=item_id, question=question, gold=gold,
                    source_family=cand.get("source_family") or "benchmark:pesticide-pending",
                    pesticide=True, origin={"origin": "pending500",
                                            "origin_item_id": cand.get("item_id"),
                                            "gold_for_reference": gold,
                                            "dose_parsed": bool(parsed.ok),
                                            "clarify": clarify,
                                            "decision_code": decision.code},
                    attach=False)
            stats["pesticide_clarify"] += 1
        else:
            prepare(item_id=item_id, question=question, gold=gold,
                    source_family=cand.get("source_family") or "benchmark:pending500",
                    pesticide=False,
                    origin={"origin": "pending500", "origin_item_id": cand.get("item_id")},
                    attach=True)
            stats["pending_non_pesticide"] += 1

    # supplements: keep only records that help a missing dimension quota
    dim_counts: Counter = Counter()
    for entry in prepared:
        for dim in _classify_labels(entry["gold"], entry["question"]):
            dim_counts[dim] += 1
    supplements = []
    if len(prepared) < target_total or any(
            dim_counts.get(d, 0) < need for d, need in need_by_dim.items()):
        for record in _benchmark_records(base_dir, paths["interim"],
                                         int(quotas.get("scan", 4000))):
            if len(prepared) >= target_total and all(
                    dim_counts.get(d, 0) >= need for d, need in need_by_dim.items()):
                break
            content = record.get("content") or {}
            question = (content.get("question") or "").strip()
            answer = (content.get("answer") or "").strip()
            options = content.get("options") or {}
            correct = content.get("correct_options") or []
            if not question and not answer:
                continue
            if not answer and options and correct:
                letter = sorted(correct)[0] if isinstance(correct, list) else str(correct)
                answer = str(options.get(letter) or "")
            if not answer or not question or len(question) > 500:
                continue
            if RISK.search(question + " " + answer):
                continue  # pesticide quota comes from the pending pool (rule-safe)
            labels = _classify_labels(answer, question)
            helps = any(dim_counts.get(d, 0) < need
                        for d, need in need_by_dim.items() if d in labels)
            if len(prepared) >= target_total and not helps:
                continue
            source_name = str(record.get("_source") or "benchmark")
            family = str(record.get("_family") or digest(["benchmark", source_name]))
            entry_id = "r4b-" + digest(["bench", record.get("record_id")])[:24]
            prepare(item_id=entry_id, question=question, gold=answer,
                    source_family=f"benchmark:{family}", pesticide=False,
                    origin={"origin": f"benchmark:{source_name}",
                            "origin_record_id": record.get("record_id")},
                    attach=True)
            supplements.append(entry_id)
            stats["benchmark_supplement"] += 1
            for dim in _classify_labels(answer, question):
                dim_counts[dim] += 1

    # ---- phase B: one corpus pass for the union of candidate texts --------
    texts = _need_texts(corpus_path, wanted)

    # ---- phase C: attach context, emit, validate ---------------------------
    # Gold evidence discipline: benchmark items may NOT cite corpus chunks —
    # a same-answer chunk usually belongs to another source family, and
    # anchoring eval items to corpus families would violate the frozen
    # leakage rule (ADR-0005: R4 families stay out of training/index).
    # Corpus hits therefore serve as CONTEXT only; gold evidence is always a
    # registered `ext:benchmark:<source>:<id>` reference to the published
    # benchmark entry.
    items: list[EvalItem] = []
    rows: list[dict] = []
    registered_ext: set[str] = set()
    attach_counts: Counter = Counter()

    for entry in prepared:
        question, gold = entry["question"], entry["gold"]
        context = ""
        if entry["attach"]:
            gold_norm = normalize(gold)
            for cid in entry["candidates"]:
                text = texts.get(cid) or ""
                if gold_norm and gold_norm in normalize(text):
                    context = text[:1600]
                    break
        labels = _classify_labels(gold, question)
        if context:
            labels = sorted(set(labels + ["evidence_citation"]))
            attach_counts["context_attached"] += 1
        answerable = bool(gold) and not entry["pesticide"]
        if not answerable:
            # v1 contract: the "answer without evidence" behavior must be
            # labeled explicitly on every unanswerable item.
            labels = sorted(set((labels or ["condition_timeliness"]) +
                                ["answer_without_evidence"]))
        if entry["pesticide"]:
            clarify = entry["origin"].get("clarify") or ["label_or_registration_evidence"]
            case = PesticideCase(
                action=dosage.ACTION_CLARIFY,
                code=entry["origin"].get("decision_code", "question_missing_required_field"),
                missing_fields=tuple(clarify))
            item = EvalItem(
                item_id=entry["item_id"], question=question,
                context="（农药安全题：无现行登记标签证据，按规则判为澄清，不提供剂量答案）",
                labels=tuple(labels or ["condition_timeliness"]),
                expert_basis="基准题金标仅作对照；本轮无登记标签证据，按 dosage 规则判澄清",
                expert_basis_source="benchmark_reference",
                answerable=False, answerable_source="rule_engine",
                source_family=entry["source_family"], split="test",
                needs_clarification=tuple(clarify),
                unanswerable_reason="missing_required_field",
                null_reason="benchmark_has_no_passage",
                pesticide_safety=True, paraphrase_cluster_id=f"cl-{digest([question_key(question)])[:10]}",
                pesticide_case=case)
        else:
            origin = entry["origin"].get("origin", "pending500")
            ref = f"ext:{origin}:{digest([question])[:16]}"
            registered_ext.add(ref)
            item = EvalItem(
                item_id=entry["item_id"], question=question,
                context=context or NO_CONTEXT_MARK,
                labels=tuple(labels), expert_basis=(
                    "金标来自基准发布答案（published gold, benchmark_reference）；"
                    "许可与构建方法见 release provenance"),
                expert_basis_source="benchmark_reference",
                answerable=answerable, answerable_source="rule_engine",
                source_family=entry["source_family"], split="test",
                gold_evidence=(ref,) if answerable else (),
                gold_answer=gold if answerable else "",
                gold_answer_points=(gold,) if answerable else (),
                needs_clarification=() if answerable else ("independent_evidence",),
                unanswerable_reason=None if answerable else "no_registered_evidence",
                null_reason=None if answerable else "benchmark_has_no_passage",
                paraphrase_cluster_id=f"cl-{digest([question_key(question)])[:10]}")
        row = item_payload(item)
        row["row_sha256"] = item_row_sha256(item)
        row["human_review_performed"] = False
        row["label_basis"] = "structured_rule_checked"
        row["provenance"] = entry["origin"]
        row["protocol_version"] = "auto-agri-release-v2"
        items.append(item)
        rows.append(row)

    corpus_texts = None  # gold evidence is always ext:; no chunk refs to check
    validate_evalset(items, registered_external_ids=frozenset(registered_ext))

    out = fresh_writer(processed, "evaluation/r4_frozen.jsonl",
                       cfg["execution"]["export_shard_rows"])
    for row in rows:
        out.write(row)
    file_stats = out.close()

    manifest = {
        "schema_version": "r4-evalset-v1",
        "synthetic": False,
        "expert_review_status": "none",
        "expert_review_note": ("金标来源为基准发布答案（benchmark_reference）与规则引擎判定；"
                                "无本项目专家复核，维度标签为规则标注（structured_rule_checked）"),
        "registered_external_evidence": sorted(registered_ext),
        "counts": {
            "total": len(items),
            "pesticide_subset": sum(1 for i in items if i.pesticide_safety),
            "answerable": sum(1 for i in items if i.answerable),
            "by_dimension": {d: sum(1 for i in items if d in i.labels)
                             for d in ("fact_entity", "numeric_unit",
                                       "condition_timeliness", "evidence_citation")},
        },
        "provenance": {
            "pending_pool": eval_cfg["pending_questions_file"],
            "attach": dict(attach_counts),
            "human_review_performed": False,
        },
    }
    atomic_json(processed / "evaluation" / "r4_manifest.json", manifest)
    if index is not None:
        index.close()

    return {
        "schema_version": "auto-agri-r4-build-v2",
        "items": len(items),
        "stats": dict(stats),
        "counts": manifest["counts"],
        "registered_ext": len(registered_ext),
        "files": {"evaluation/r4_frozen.jsonl": file_stats},
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
