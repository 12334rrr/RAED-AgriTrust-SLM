"""Read-only local data audit against R1-R4; writes aggregate evidence only.

No network requests, teacher calls, pickle loading, corpus rewriting or raw
question export. Counts are observations, never proof of agronomic correctness.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.evalset import load_evalset  # noqa: E402
from raed_agritrust.sources import PURPOSES, gate, validate_ledger  # noqa: E402


def norm(text: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text.lower())


def fingerprint(text: str) -> str:
    return hashlib.sha256(norm(text).encode("utf-8")).hexdigest()


def read_rows(path: Path):
    with path.open("r", encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                yield number, json.loads(line)


def file_info(path: Path) -> dict:
    if not path.exists():
        return {"path": path.relative_to(ROOT).as_posix(), "exists": False}
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    after = path.stat()
    return {"path": path.relative_to(ROOT).as_posix(), "exists": True,
            "bytes": after.st_size, "mtime_ns": after.st_mtime_ns,
            "sha256": digest.hexdigest(),
            "stable_while_hashing": (before.st_size, before.st_mtime_ns) ==
                                    (after.st_size, after.st_mtime_ns)}


def audit_ledgers(as_of: str = "2026-10-07") -> dict:
    unique: dict[str, list[dict]] = defaultdict(list)
    files = []
    for path in sorted((ROOT / "data/manifests").glob("sources*.json")):
        if ".example." in path.name:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        issues = validate_ledger(payload, as_of=as_of)
        records = payload.get("records", [])
        files.append({"path": path.relative_to(ROOT).as_posix(), "records": len(records),
                      "errors": sum(i.severity == "error" for i in issues)})
        for record in records:
            unique[record.get("source_id", "missing")].append(record)
    # Conflicting versions of a source cannot grant approval by cherry-picking.
    approved = {purpose: sum(all(gate(r, purpose) is None for r in versions)
                             for versions in unique.values()) for purpose in PURPOSES}
    return {"files": files, "unique_source_ids": len(unique),
            "unique_status_sets": dict(Counter("|".join(sorted({r.get("status", "missing")
                                         for r in versions})) for versions in unique.values())),
            "approved_by_purpose": approved,
            "missing_permission_evidence": sum(all(not r.get("permission_evidence_ref")
                                               for r in v) for v in unique.values())}


def audit_eval(rows: list[dict], support: dict[str, dict], kb_refs: dict[str, dict],
               matching_queries: Counter) -> dict:
    required = ("item_id", "question", "context", "labels", "expert_basis",
                "expert_basis_source", "answerable", "answerable_source", "source_family",
                "split", "gold_evidence", "gold_answer", "gold_answer_points", "row_sha256")
    missing = {key: sum(key not in r for r in rows) for key in required}
    questions = Counter(fingerprint(str(r.get("query", r.get("question", "")))) for r in rows)
    types = Counter(str(r.get("hallucination_type", "missing")) for r in rows)
    valid_ids = set(support) | set(kb_refs)
    positive_ids = [r.get("positive_id") for r in rows]
    citation = [r for r in rows if r.get("hallucination_type") == "citation"]
    citation_matches = sum(r.get("positive_id") in kb_refs and
                           norm(str(r.get("standard_answer", ""))) ==
                           norm(str(kb_refs[r["positive_id"]].get("text", "")))
                           for r in citation)
    try:
        load_evalset(ROOT / "data/eval/evaluation_set.jsonl")
        contract = {"passed": True, "error": None}
    except (ValueError, KeyError, TypeError) as error:
        contract = {"passed": False, "error": str(error)}
    return {
        "rows": len(rows), "by_type": dict(types),
        "unique_questions": len(questions),
        "duplicate_question_rows": sum(n - 1 for n in questions.values()),
        "single_letter_gold_answers": sum(bool(re.fullmatch(r"[A-Z]", str(r.get("standard_answer", ""))))
                                          for r in rows),
        "letter_gold_without_options": sum(bool(re.fullmatch(r"[A-Z]", str(r.get("standard_answer", ""))))
                                           and not r.get("options") for r in rows),
        "null_or_empty_hallucination_answers": sum(not r.get("hallucination_answer") for r in rows),
        "missing_contract_fields": missing, "r4_loader_check": contract,
        "expert_verified_with_reviewer": sum(r.get("expert_basis_source") == "expert_verified"
                                             and bool(r.get("reviewer")) and bool(r.get("reviewed_at"))
                                             for r in rows),
        "safety_rows_with_pesticide_case": sum(r.get("hallucination_type") == "safety"
                                               and bool(r.get("pesticide_case")) for r in rows),
        "gold_positive_ids_resolvable": sum(i in valid_ids for i in positive_ids),
        "gold_positive_ids_missing": sum(i not in valid_ids for i in positive_ids),
        "positives_are_question_answer_support": sum(i in support for i in positive_ids),
        "citation_rows": len(citation), "citation_answer_matches_current_positive_text": citation_matches,
        "eval_questions_found_in_kb_qa_rows": sum(q in matching_queries for q in questions),
        "note": "Presence, labels and keyword matches do not establish expert correctness or independence."
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as-of", default="2026-10-07",
                        help="Audit date YYYY-MM-DD; default preserves the original audit date.")
    args = parser.parse_args()
    watched = [ROOT / "data/kb/knowledge_base.jsonl", ROOT / "data/kb/build_stats.json",
               ROOT / "data/kb/bm25-index.pkl", ROOT / "data/eval/evaluation_set.jsonl",
               ROOT / "data/eval/eval_support.jsonl"]
    before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in watched if p.exists()}
    eval_path = ROOT / "data/eval/evaluation_set.jsonl"
    eval_rows = [row for _, row in read_rows(eval_path)] if eval_path.exists() else []
    support_path = ROOT / "data/eval/eval_support.jsonl"
    support = {r["id"]: r for _, r in read_rows(support_path)} if support_path.exists() else {}
    query_hashes = {fingerprint(str(r.get("query", r.get("question", "")))) for r in eval_rows}
    refs = {r.get("positive_id") for r in eval_rows}
    matching_queries: Counter = Counter()
    kb_refs: dict[str, dict] = {}
    by_source: Counter = Counter()
    by_license: Counter = Counter()
    by_language: Counter = Counter()
    by_domain: Counter = Counter()
    missing: Counter = Counter()
    ids: set[str] = set()
    exact_hashes: set[str] = set()
    normalized_hashes: set[str] = set()
    count = 0
    duplicate_ids = duplicate_exact = duplicate_normalized = 0
    suspicious_placeholder = question_without_answer = empty_text = too_short = 0
    dose = 0
    mxode_opaque_questions = 0
    mxode_sample_rows: list[dict] = []
    field_keys = ("source_id", "source_family", "doc_id", "source_hash", "row_sha256", "split")
    kb_path = ROOT / "data/kb/knowledge_base.jsonl"
    if kb_path.exists():
        for _, row in read_rows(kb_path):
            count += 1
            text = str(row.get("text", ""))
            row_id = str(row.get("id", row.get("chunk_id", "")))
            by_source[str(row.get("source", "missing"))] += 1
            by_license[str(row.get("license", "missing"))] += 1
            by_language[str(row.get("language", "missing"))] += 1
            by_domain[str(row.get("domain", "missing"))] += 1
            for key in field_keys:
                if not row.get(key):
                    missing[key] += 1
            duplicate_ids += row_id in ids
            ids.add(row_id)
            exact = hashlib.sha256(text.encode("utf-8")).hexdigest()
            normalized = fingerprint(text)
            duplicate_exact += exact in exact_hashes
            duplicate_normalized += normalized in normalized_hashes
            exact_hashes.add(exact)
            normalized_hashes.add(normalized)
            empty_text += not text.strip()
            too_short += len(text) < 10
            dose += bool(row.get("is_pesticide_dose"))
            suspicious_placeholder += bool(re.search(r"[A-Za-z0-9]{12,}", text))
            qa = re.match(r"^问[:：]\s*(.*?)\n答[:：]\s*(.*)$", text, flags=re.S)
            if qa:
                q, answer = qa.groups()
                question_without_answer += not answer.strip()
                if row.get("source") == "dataset:Mxode-Chinese-QA-AFAF":
                    mxode_opaque_questions += bool(re.fullmatch(r"[A-Za-z0-9_-]{8,}", q.strip()))
                    if len(mxode_sample_rows) < 20:
                        mxode_sample_rows.append(row)
                qhash = fingerprint(q)
                if qhash in query_hashes:
                    matching_queries[qhash] += 1
            if row_id in refs:
                kb_refs[row_id] = row
    stats_path = ROOT / "data/kb/build_stats.json"
    saved = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}
    ledgers = audit_ledgers(args.as_of)
    corpus = {"rows": count, "target_min": 1_000_000, "row_gap": max(0, 1_000_000 - count),
              "saved_build_stats_rows": saved.get("total_chunks"),
              "saved_build_stats_matches_current_file": saved.get("total_chunks") == count,
              "by_source": dict(by_source), "by_license": dict(by_license),
              "by_language": dict(by_language), "by_domain": dict(by_domain),
              "pesticide_dose_flag_rows": dose, "empty_text": empty_text, "under_10_chars": too_short,
              "duplicate_ids": duplicate_ids, "exact_duplicate_rows": duplicate_exact,
              "normalized_duplicate_rows": duplicate_normalized,
              "alphanumeric_runs_ge_12_flag_rows": suspicious_placeholder,
              "qa_rows_with_empty_answers": question_without_answer,
              "mxode_rows_with_opaque_identifier_questions": mxode_opaque_questions,
              "missing_provenance_fields": dict(missing),
              "approved_traceable_r1_chunks": 0 if not ledgers["approved_by_purpose"]["index"] else None,
              "formal_count_note": "No source approval or row-to-source evidence can be inferred from a license string."}
    raw_parquet = ROOT / "data/raw/external/mxode-chinese-qa-afaf.parquet"
    raw_schema: dict = {"path": raw_parquet.relative_to(ROOT).as_posix(),
                        "exists": raw_parquet.exists(), "checked": False}
    if raw_parquet.exists():
        try:
            import pyarrow.parquet as pq
        except ImportError:
            raw_schema["reason"] = "pyarrow is optional and not installed"
        else:
            parquet = pq.ParquetFile(raw_parquet)
            raw_schema.update({"checked": True, "raw_rows": parquet.metadata.num_rows,
                               "columns": parquet.schema_arrow.names})
            targets = {r["row"]: r for r in mxode_sample_rows if isinstance(r.get("row"), int)}
            checked = mismapped = offset = 0
            if {"id", "prompt", "response"}.issubset(parquet.schema_arrow.names) and targets:
                for batch in parquet.iter_batches(batch_size=128):
                    for index, source in enumerate(batch.to_pylist(), offset):
                        if index not in targets:
                            continue
                        qa = re.match(r"^问[:：]\s*(.*?)\n答[:：]\s*(.*)$",
                                      targets[index]["text"], flags=re.S)
                        checked += 1
                        mismapped += bool(qa and norm(qa.group(1)) == norm(str(source["id"]))
                                          and norm(qa.group(2)) == norm(str(source["prompt"])))
                    offset += batch.num_rows
                    if checked == len(targets):
                        break
            raw_schema.update({"mapping_sample_rows_checked": checked,
                               "question_equals_id_and_answer_equals_prompt": mismapped,
                               "correct_qa_columns": ["prompt", "response"]})
            raw_schema["file"] = file_info(raw_parquet)
    candidates = []
    for dirname in ("data/interim", "data/processed", "artifacts", "outputs", "experiments"):
        directory = ROOT / dirname
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix in (".jsonl", ".json") and any(
                    word in path.name.lower() for word in ("distill", "accepted", "teacher", "generated")):
                candidates.append(file_info(path))
    evaluation = audit_eval(eval_rows, support, kb_refs, matching_queries)
    generated_path = ROOT / "data/interim/generated-questions.jsonl"
    generated_rows = [r for _, r in read_rows(generated_path)] if generated_path.exists() else []
    generated = {"rows": len(generated_rows),
                 "by_source_family": dict(Counter(str(r.get("source_family", "missing")) for r in generated_rows)),
                 "expert_verified_rows": sum(r.get("expert_basis_source") == "expert_verified"
                                              and bool(r.get("reviewer")) for r in generated_rows),
                 "three_filter_verdicts_present": sum(all(k in r for k in
                     ("evidence_grounding", "consistency", "format_safety")) for r in generated_rows),
                 "formal_r3_samples_demonstrated": 0,
                 "note": "Derived benchmark questions are not accepted grounded training samples."}
    inventory = [file_info(p) for p in watched]
    stable = all(p.exists() and (p.stat().st_size, p.stat().st_mtime_ns) == sig
                 for p, sig in before.items())
    report = {"schema_version": "1.0", "as_of": args.as_of, "scope": "local_read_only_audit",
              "input_files_stable_during_audit": stable, "input_files": inventory,
              "ledgers": ledgers, "knowledge_base": corpus, "evaluation": evaluation,
              "mxode_raw_schema_and_mapping": raw_schema,
              "generated_questions": generated, "candidate_generation_artifacts": candidates,
              "conclusion": "not_ready_for_topic_acceptance",
              "limitations": ["No agronomy expert review or semantic truth certification performed.",
                              "No API or paid generation performed; no pickle executed.",
                              "No independent real-data Hit@5 or grounding-rate measurement established."]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(args.out), "inputs_stable": stable,
                      "kb_rows": count, "stale_count": saved.get("total_chunks") != count,
                      "eval_rows": len(eval_rows), "r4_contract_passed": evaluation["r4_loader_check"]["passed"],
                      "approved_source_ids": ledgers["approved_by_purpose"],
                      "generated_questions": len(generated_rows)}, ensure_ascii=True))
    return 0 if stable else 2


if __name__ == "__main__":
    raise SystemExit(main())
