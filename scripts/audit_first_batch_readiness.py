"""Read-only aggregate audit of a completed first-batch run.

Does not export raw text, modify data, approve sources, or certify agronomic truth.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from audit_data_readiness import ROOT, audit_ledgers, file_info


def rows(path: Path):
    with path.open(encoding="utf-8-sig") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    paths = [run_dir / name for name in (
        "process_ledger.jsonl", "purpose_eligibility.jsonl", "summary.json",
        "input_manifest.json", "sample_manifest.json", "run_manifest.json", "COMPLETED")]
    signatures = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in paths}
    saved = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    inventory = json.loads((run_dir / "input_manifest.json").read_text(encoding="utf-8"))
    sources: dict[str, Counter] = defaultdict(Counter)
    states: Counter = Counter()
    missing: Counter = Counter()
    chunk_states: Counter = Counter()
    record_ids: set[str] = set()
    chunk_ids: set[str] = set()
    candidate_text_hashes: set[str] = set()
    duplicate_records_by_source: Counter = Counter()
    duplicate_records = duplicate_chunks = duplicate_candidate_texts = 0
    invalid_spans = rows_total = 0
    for row in rows(run_dir / "process_ledger.jsonl"):
        rows_total += 1
        source = row.get("source", "missing")
        status = row.get("status", "missing")
        sources[source]["records"] += 1
        sources[source][status] += 1
        states[status] += 1
        record_id = row.get("record_id", "")
        duplicate_records += record_id in record_ids
        if record_id in record_ids:
            duplicate_records_by_source[source] += 1
        record_ids.add(record_id)
        for field in ("source_id", "snapshot_id", "source_hash", "split",
                      "dedup_group_id", "raw_text"):
            if field not in row or row[field] in (None, ""):
                missing[field] += 1
        text = row.get("normalized_text", "")
        chunks = row.get("chunks", [])
        sources[source]["emitted_chunks"] += len(chunks)
        sources[source][f"{status}_chunks"] += len(chunks)
        chunk_states[status] += len(chunks)
        for chunk in chunks:
            chunk_id = chunk.get("chunk_id", "")
            duplicate_chunks += chunk_id in chunk_ids
            chunk_ids.add(chunk_id)
            start, end = chunk.get("char_range", [-1, -1])
            if not (0 <= start < end <= len(text)) or chunk.get("text") != text[start:end]:
                invalid_spans += 1
            if status == "content_candidate":
                digest = hashlib.sha256(chunk.get("text", "").encode("utf-8")).hexdigest()
                duplicate_candidate_texts += digest in candidate_text_hashes
                candidate_text_hashes.add(digest)
        flags = row.get("flags", {})
        if status == "content_candidate":
            sources[source]["candidate_pending_expert_flag"] += bool(flags.get("needs_expert_review"))
            sources[source]["candidate_qa_structure_flag"] += bool(flags.get("qa_pair_valid"))
    reported_purposes: Counter = Counter()
    purpose_total = 0
    for row in rows(run_dir / "purpose_eligibility.jsonl"):
        purpose_total += 1
        for field, value in row.items():
            if field.startswith("formal_") and value is True:
                reported_purposes[field] += 1
    ledger = audit_ledgers(args.as_of)
    files = [file_info(p) for p in paths]
    stable = all((p.stat().st_size, p.stat().st_mtime_ns) == signature
                 for p, signature in signatures.items())
    conservation = rows_total == saved.get("sampled_total") == purpose_total == sum(states.values())
    report = {
        "schema_version": "1.0", "as_of": args.as_of,
        "scope": "read_only_first_batch_aggregate_verification",
        "run_dir": run_dir.relative_to(ROOT).as_posix(),
        "input_files_stable_during_audit": stable,
        "files": files,
        "raw_populations_from_existing_inventory": {
            "agris_record_start_markers": inventory["sources"]["agris_ods"]["records_total"],
            "agris_files": inventory["sources"]["agris_ods"]["files"],
            "mxode_parquet_rows": inventory["sources"]["mxode"]["rows"],
            "unique_web_snapshots": inventory["sources"]["crawled_html"]["unique_snapshots"],
            "benchmark_qa_pool_rows": inventory["sources"]["benchmark_qa"]["records"],
            "note": "Cached first-batch inventory, not a new full raw-file parse or a qualified count.",
        },
        "observed": {
            "records": rows_total, "unique_record_ids": len(record_ids),
            "duplicate_record_ids": duplicate_records,
            "duplicate_record_ids_by_source": dict(duplicate_records_by_source),
            "record_id_uniqueness_verified": duplicate_records == 0,
            "terminal_states": dict(states),
            "by_source": {key: dict(value) for key, value in sorted(sources.items())},
            "chunks_by_record_state": dict(chunk_states),
            "emitted_chunks": sum(chunk_states.values()),
            "unique_chunk_ids": len(chunk_ids), "duplicate_chunk_ids": duplicate_chunks,
            "candidate_unique_exact_text_chunks": len(candidate_text_hashes),
            "candidate_exact_text_duplicate_chunks": duplicate_candidate_texts,
            "invalid_chunk_ranges_or_text": invalid_spans,
            "missing_full_pipeline_fields": dict(missing),
            "purpose_rows": purpose_total,
            "pipeline_reported_formal_flags": dict(reported_purposes),
            "saved_formal_flags": saved.get("formal_counts"),
            "conservation_verified": conservation,
        },
        "source_gate": ledger,
        "verified_formal_counts": {
            "index_records": 0 if not ledger["approved_by_purpose"]["index"] else None,
            "train_records": 0 if not ledger["approved_by_purpose"]["train"] else None,
            "accepted_r3_distillation_samples_demonstrated": 0,
            "note": "Hardcoded first-batch rights flags are not source-gate approvals or three-filter acceptance.",
        },
        "limitations": [
            "Content candidates are automated signals, not verified agricultural facts.",
            "Only this batch was recounted; global deduplication and full cleaning were not run.",
            "No expert review, network request, teacher generation, or training was performed.",
            "The batch's retained_records counter includes rejected out-of-scope rows.",
            "Emitted chunks include rejected duplicate records; use candidate chunk counts separately.",
            "Raw population estimates require stratum weights and cannot prove final qualified counts.",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(args.out), "stable": stable, "conservation": conservation,
                      "records": rows_total, "states": dict(states),
                      "chunks_by_state": dict(chunk_states),
                      "candidate_unique_exact_text_chunks": len(candidate_text_hashes),
                      "approved_sources": ledger["approved_by_purpose"]}, ensure_ascii=False))
    return 0 if (stable and conservation and not duplicate_records
                 and not duplicate_chunks and not invalid_spans) else 2


if __name__ == "__main__":
    raise SystemExit(main())
