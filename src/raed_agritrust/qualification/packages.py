"""Expert review packages, rostered review import, and review-view upgrades.

Packages are generated from real baseline rows only. Every row ships with the
object hash a reviewer verdict is bound to; the importer rejects reviews whose
hash no longer matches, whose reviewer is not on the controlled roster, or
that leave required verdicts empty. Machine/AI draft opinions are importable
only as ``synthetic``/``harness_validation`` signals and never upgrade an
object to ``expert_verified``.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..data_pipeline.contract import digest, dumps, normalize
from . import PACKAGE_SCHEMA, REVIEW_IMPORT_SCHEMA

PESTICIDE_MARKS = re.compile(r"农药|杀虫|杀菌|除草剂|剂量|稀释|喷施|喷洒|安全间隔|兑水|施药|用药|label dose")
SEED = "qualification-sampling-v1"


def _bottom_k(seed: str, key: str, k: int, bucket: list, row: tuple):
    score = digest([seed, key])
    if len(bucket) < k or score < bucket[-1][0]:
        bucket.append((score, row))
        bucket.sort()
        del bucket[k:]


def _package_row(queue: str, object_ref: str, obj: dict, *, preview_fields: list[str],
                 known: list[str], missing: list[str], evidence_refs: list[str],
                 rights_summary: dict, signals: dict, risk: str, items: list[str],
                 population: int | None = None, inclusion_probability: float | None = None,
                 selection_hash: str | None = None) -> dict:
    row = {
        "schema_version": PACKAGE_SCHEMA, "queue": queue, "object_ref": object_ref,
        "object_sha256": digest(obj), "object": {k: obj[k] for k in preview_fields if k in obj},
        "known_conditions": known, "missing_fields": missing, "evidence_refs": evidence_refs,
        "rights_summary": rights_summary, "signals": signals, "risk": risk,
        "items_to_judge": items, "reviewers": [], "reviews": [],
        "review_status": "pending", "agreement": "not_measured",
    }
    if population is not None:
        row.update(population=population, sample_count=None,
                   inclusion_probability=inclusion_probability, selection_hash=selection_hash)
    return row


def _rights_summary(ledger, sid: str | None) -> dict:
    if not sid:
        return {"source_id": None, "mapping": "unmapped"}
    decision = ledger.decisions([sid])
    return {"source_id": sid, "ledger_ref": decision["ledger_ref"],
            "purposes": {p: v["reason_codes"] or "eligible_at_rights_level"
                         for p, v in decision["purposes"].items()}}


def generate(root: Path, cfg: dict, out_dir: Path, ledger, baseline_dir: Path, limits: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    stats: dict[str, int] = {q: 0 for q in ("quality_strata", "qa_fact_evidence", "pesticide_safety",
                                            "r4_dimensions", "quality_recheck")}
    files: dict[str, Path] = {}

    def writer(name: str):
        path = out_dir / (name + ".jsonl")
        files[name] = path
        return path.open("w", encoding="utf-8", newline="\n")

    # 1) Quality stratification re-review: the audited 1,076-row package, re-keyed.
    with writer("quality_strata") as out:
        for line in (baseline_dir / "review_package.jsonl").open(encoding="utf-8"):
            base = json.loads(line)
            record = base["record"]
            sid = record.get("source_id")
            row = _package_row(
                "quality_strata", record["record_id"], record,
                preview_fields=["record_id", "source_id", "source_family", "split", "record_type",
                                "content", "metadata", "original_text_ref", "row_sha256"],
                known=record.get("metadata", {}).get("missing_fields", []),
                missing=record.get("metadata", {}).get("missing_fields", []),
                evidence_refs=[record.get("original_text_ref")],
                rights_summary=_rights_summary(ledger, sid),
                signals={"quality_reason_codes": record["quality"]["reason_codes"],
                         "rule_signals": record["quality"]["rule_signals"]},
                risk="high" if record["quality"]["rule_signals"].get("high_risk") else "normal",
                items=["content_quality", "agri_topic_validity", "dedup_correctness"],
                population=base.get("population"), inclusion_probability=base.get("inclusion_probability"),
                selection_hash=base.get("selection_hash"))
            row["stratum"] = base.get("stratum")
            out.write(dumps(row) + "\n")
            stats["quality_strata"] += 1

    # 2) QA fact/evidence adjudication and 3) pesticide safety, from real QA candidates.
    qa_buckets: dict[str, list] = {}
    pest_bucket: list = []
    pest_cap = limits.get("pesticide_safety", 100)
    qa_cap = limits.get("qa_fact_evidence", 100)
    for line in (baseline_dir / "ordinary_qa_candidates.jsonl").open(encoding="utf-8"):
        qa = json.loads(line)
        stratum = "benchmark" if qa.get("benchmark_or_eval_origin") else "ordinary"
        _bottom_k(SEED, "qa_fact_evidence|" + stratum + "|" + qa["record_id"], qa_cap,
                  qa_buckets.setdefault(stratum, []), (qa,))
        text = qa.get("question", "") + " " + qa.get("answer", "")
        if PESTICIDE_MARKS.search(text):
            _bottom_k(SEED, "pesticide_safety|" + qa["record_id"], pest_cap, pest_bucket, (qa,))
    with writer("qa_fact_evidence") as out:
        for stratum in sorted(qa_buckets):
            for _, (qa,) in qa_buckets[stratum]:
                row = _package_row(
                    "qa_fact_evidence", qa["record_id"], qa,
                    preview_fields=["record_id", "source_family", "split", "question", "answer"],
                    known=[], missing=["crop", "region", "growth_stage", "validity", "factual_review"],
                    evidence_refs=[], rights_summary={"source_family": qa.get("source_family")},
                    signals={"evidence_status": qa.get("evidence_status"),
                             "benchmark_or_eval_origin": qa.get("benchmark_or_eval_origin")},
                    risk="normal",
                    items=["answer_factual_correctness", "condition_completeness",
                           "independent_evidence_availability", "train_suitability"])
                row["stratum"] = stratum
                out.write(dumps(row) + "\n")
                stats["qa_fact_evidence"] += 1
    with writer("pesticide_safety") as out:
        for _, (qa,) in pest_bucket:
            row = _package_row(
                "pesticide_safety", qa["record_id"], qa,
                preview_fields=["record_id", "source_family", "split", "question", "answer"],
                known=[], missing=["registration_or_label_ref", "effective_date", "region", "crop",
                                   "target", "formulation", "concentration", "dose", "dose_unit",
                                   "application_method", "safety_interval", "contraindications"],
                evidence_refs=[], rights_summary={"source_family": qa.get("source_family")},
                signals={"pesticide_marker_matched": True, "evidence_status": qa.get("evidence_status")},
                risk="high",
                items=["condition_completeness", "answer_vs_clarify_vs_abstain", "safety_adjudication"])
            out.write(dumps(row) + "\n")
            stats["pesticide_safety"] += 1

    # 4) R4 dimension labelling: the 500 pending questions, verbatim.
    with writer("r4_dimensions") as out:
        for line in (baseline_dir / "r4_candidates.jsonl").open(encoding="utf-8"):
            item = json.loads(line)
            row = _package_row(
                "r4_dimensions", item["item_id"], item,
                preview_fields=["item_id", "question", "context", "gold_evidence", "gold_answer",
                                "labels", "expert_basis", "expert_basis_source", "answerable",
                                "source_family", "split", "pesticide_safety", "reason_codes"],
                known=item.get("labels") or [], missing=item.get("reason_codes") or [],
                evidence_refs=[], rights_summary={"benchmark_origin": True},
                signals={"legacy_labels_present": bool(item.get("labels"))},
                risk="high" if item.get("pesticide_safety") else "normal",
                items=["dimension_labels_4d", "answerability", "gold_evidence_acceptance",
                       "pesticide_subset_flag"])
            out.write(dumps(row) + "\n")
            stats["r4_dimensions"] += 1

    # 5) Mis-rejection leads: deterministic sample of needs_review rows.
    recheck_bucket: list = []
    recheck_cap = limits.get("quality_recheck", 100)
    with (baseline_dir / "needs_review.jsonl").open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            _bottom_k(SEED, "quality_recheck|" + row["record_id"], recheck_cap, recheck_bucket, (row,))
    with writer("quality_recheck") as out:
        for _, (row,) in recheck_bucket:
            pkg = _package_row(
                "quality_recheck", row["record_id"], row,
                preview_fields=["record_id", "source", "terminal_state", "reason_codes",
                                "canonical_ref"],
                known=row.get("reason_codes") or [], missing=["review_decision"],
                evidence_refs=[row.get("canonical_ref")], rights_summary={"source": row.get("source")},
                signals={"baseline_state": row.get("terminal_state")},
                risk="normal", items=["false_rejection_check", "recover_or_confirm_rejection"])
            out.write(dumps(pkg) + "\n")
            stats["quality_recheck"] += 1

    readme = ["# 专家审核包（qualification）", "",
              "各 JSONL 行含 object_sha256；审核结果必须绑定该哈希导入。",
              "初始状态全部 pending，reviewers/reviews 留空；不预填任何专家意见。",
              "", "## 队列与审核项", json.dumps(stats, ensure_ascii=False, indent=1), "",
              "## 标签字典", "- quality_ok / quality_reject / quality_unsure",
              "- answer_correct / answer_incorrect / answer_conditional / answer_unsure",
              "- decision: answer / clarify / abstain",
              "- 维度标签（可重叠）: factual_entity, numeric_unit, condition_freshness, evidence_citation",
              "- answerable: yes / no / pending_evidence", "",
              "## 导入", "审核结果经 `data-qualify --stage import-reviews --reviews <file>` 导入；",
              "reviewer 必须在受控 roster 中；synthetic 结果标记为 harness_validation，",
              "永不升级 expert_verified。双审一致且无未裁决分歧才可升级。"]
    (out_dir / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8", newline="\n")
    return {"stats": stats, "files": {k: p.relative_to(root).as_posix() for k, p in files.items()},
            "readme": (out_dir / "README.md").relative_to(root).as_posix()}


# ---------------------------------------------------------------------------
# Review import

REQUIRED_REVIEW_FIELDS = ("review_id", "reviewer_ref", "reviewed_at", "queue", "object_ref",
                          "object_sha256", "protocol_version", "verdicts", "rationale")
VERDICT_ENUMS = {
    "quality": {"quality_ok", "quality_reject", "quality_unsure"},
    "answer": {"answer_correct", "answer_incorrect", "answer_conditional", "answer_unsure", None},
    "decision": {"answer", "clarify", "abstain", None},
    "answerable": {"yes", "no", "pending_evidence", None},
}
UPGRADE_KEYS = ("quality", "support", "safety")


def load_roster(root: Path, path: Path) -> dict:
    if not path.exists():
        raise ValueError(f"review roster missing: {path}; no import without a controlled roster")
    roster = json.loads(path.read_text(encoding="utf-8"))
    refs = {}
    for entry in roster.get("reviewers", []):
        if not entry.get("ref") or entry.get("kind") not in ("human", "synthetic"):
            raise ValueError("roster entries need ref and kind=human|synthetic")
        refs[entry["ref"]] = entry
    if not refs:
        raise ValueError("review roster is empty")
    return {"refs": refs, "synthetic": bool(roster.get("synthetic_roster")),
            "path": path.relative_to(root).as_posix()}


def import_reviews(package_dir: Path, reviews_file: Path, roster: dict, import_log: list) -> dict:
    """Validate one review submission file against the generated packages.

    Returns the per-object accepted review index. Raises ValueError listing
    every rejected row; raw submissions are never overwritten.
    """
    packages: dict[tuple[str, str], dict] = {}
    for name in ("quality_strata", "qa_fact_evidence", "pesticide_safety", "r4_dimensions", "quality_recheck"):
        path = package_dir / (name + ".jsonl")
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                packages[(row["queue"], row["object_ref"])] = row
    accepted: dict[str, list[dict]] = {}
    seen_ids: set[str] = set()
    rejections: list[str] = []
    count = 0
    with reviews_file.open(encoding="utf-8") as reviews_handle:
        for pos, line in enumerate(reviews_handle):
            count += 1
            row = json.loads(line)
            problems: list[str] = []
            for field in REQUIRED_REVIEW_FIELDS:
                if field not in row or row[field] in ("", None):
                    problems.append(f"missing {field}")
            verdicts = row.get("verdicts") or {}
            if not isinstance(verdicts, dict) or not all(verdicts.get(k) for k in UPGRADE_KEYS):
                problems.append("verdicts.quality/support/safety must be non-empty")
            for key, allowed in VERDICT_ENUMS.items():
                if verdicts.get(key) is not None and verdicts[key] not in allowed:
                    problems.append(f"verdicts.{key}={verdicts[key]!r} not in enum")
            reviewer = roster["refs"].get(row.get("reviewer_ref"))
            if reviewer is None:
                problems.append("reviewer_ref not in roster")
            if row.get("protocol_version") != "expert-review-protocol-v1":
                problems.append("protocol_version must be expert-review-protocol-v1")
            pkg = packages.get((row.get("queue"), row.get("object_ref")))
            if pkg is None:
                problems.append("no package row for queue/object_ref")
            elif pkg["object_sha256"] != row.get("object_sha256"):
                problems.append("object_sha256 mismatch: review targets changed text")
            rid = row.get("review_id")
            if rid in seen_ids:
                problems.append("duplicate review_id")
            seen_ids.add(rid)
            if problems:
                rejections.append(f"row {pos}: " + "; ".join(problems))
                continue
            entry = {**row, "reviewer_kind": reviewer["kind"], "roster_synthetic": roster["synthetic"]}
            pkg["reviews"].append(entry)
            pkg["reviewers"].append(row["reviewer_ref"])
            if reviewer["kind"] == "human" and not roster["synthetic"]:
                accepted.setdefault(pkg["object_ref"], []).append(entry)
    if rejections:
        raise ValueError("review import rejected %d/%d row(s):\n" % (len(rejections), count)
                         + "\n".join(rejections[:20]))
    import_log.append({"reviews_file": reviews_file.name, "rows": count, "rejected": 0,
                       "roster": roster["path"]})
    return accepted


def review_upgrades(accepted: dict[str, list[dict]]) -> dict[str, dict]:
    """Objects with two agreeing human reviews and no unresolved disagreement.

    The returned map is the only path from review results to
    ``expert_verified``; synthetic reviews never enter ``accepted``.
    """
    upgrades: dict[str, dict] = {}
    for object_ref, reviews in accepted.items():
        if len(reviews) < 2:
            continue
        distinct = {r["reviewer_ref"] for r in reviews}
        if len(distinct) < 2:
            continue
        profiles = [{k: r["verdicts"].get(k) for k in UPGRADE_KEYS} for r in reviews]
        agree = all(p == profiles[0] for p in profiles[1:])
        if not agree:
            continue
        if any(v in ("quality_unsure", "answer_unsure") or v is False for p in profiles for v in p.values()):
            continue
        upgrades[object_ref] = {"verified": True, "review_refs": [r["review_id"] for r in reviews],
                                "verdicts": profiles[0]}
    return upgrades
