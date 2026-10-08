"""Read-only comparison of historical and raw-rebuilt frozen calibration.

The comparison is not an agricultural accuracy estimate. Ambiguous historical
IDs are reported and never used to force an old-to-new reference mapping.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.exports import verify_run
from raed_agritrust.data_pipeline.store import Store


SOURCE_NAMES = {"mxode": "Mxode", "agris_ods": "AGRIS-ODS", "crawled_html": "CrawledWeb",
                "benchmark_qa": "BenchmarkQA"}


def legacy_id(namespace, value):
    return "fb-" + hashlib.sha256((namespace + "|" + value).encode()).hexdigest()[:16]


def qa_id_collisions(sample):
    groups, counts, detail = defaultdict(list), Counter(), []
    for row in sample["sources"]["benchmark_qa"]["records"]:
        groups[row["pool_id"]].append(row)
    for key, rows in sorted(groups.items()):
        if len(rows) < 2:
            continue
        origins = {(r["dataset"], r["origin_file"], str(r["item_id"])) for r in rows}
        answers = {str(r["answer"]) for r in rows}
        classification = ("same_origin_gold_conflict" if len(origins) == 1 and len(answers) > 1 else
                          "cross_origin_same_gold" if len(origins) > 1 and len(answers) == 1 else "other")
        counts["duplicate_groups"] += 1
        counts["duplicate_rows_after_first"] += len(rows) - 1
        counts[classification] += 1
        detail.append({"pool_id_sha256": hashlib.sha256(key.encode()).hexdigest(), "rows": len(rows),
                       "distinct_origin_entries": len(origins), "distinct_gold_encodings": len(answers),
                       "classification": classification})
    return {"counts": dict(counts), "groups": detail}


def audit(root, old_run, new_run):
    verified = verify_run(root, root / "data/processed/full-unification" / new_run)
    if verified["scope"] != "frozen_first_batch_calibration":
        raise ValueError("comparison requires a completed frozen calibration")
    old_dir = root / "data/quarantine/first-batch" / old_run
    new_dir = root / "data/quarantine/full-unification" / new_run
    sample_path = old_dir / "sample_manifest.json"
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    old_path = old_dir / "process_ledger.jsonl"
    original = [json.loads(line) for line in old_path.open(encoding="utf-8")]
    db = sqlite3.connect("file:" + (new_dir / "state.sqlite").as_posix() + "?mode=ro", uri=True)
    by_locator = defaultdict(list)
    by_old_id = defaultdict(list)
    sample_qa = defaultdict(set)
    for r in sample["sources"]["benchmark_qa"]["records"]:
        sample_qa[(r["dataset"], r["origin_file"], str(r["item_id"]))].add(r["pool_id"])
    new_counts = Counter()
    for rid, source, state, payload in db.execute("SELECT rid,source,state,payload FROM links ORDER BY rowid"):
        link = json.loads(payload)
        if source in ("AgriEval", "CROP", "LIVED"):
            source = "BenchmarkQA"
        new_counts[(source, state)] += 1
        record = Store.unpack(db.execute("SELECT payload FROM records WHERE rid=?", (rid,)).fetchone()[0]) if rid else None
        item = {"record_id": rid, "locator_key": link["locator_key"], "state": state,
                "reason_codes": record["quality"]["reason_codes"] if record else link.get("reason_codes", [])}
        path, upstream = link["path"], str(link.get("upstream_id", ""))
        if source == "Mxode":
            key = "parquet.row_index=" + str(link["position"]) + ";upstream_id=" + upstream
            by_locator[(source, key)].append(item)
            by_old_id[(source, legacy_id("mxode", upstream))].append(item)
        elif source == "AGRIS-ODS":
            key = Path(path).name + "#xml:id=" + upstream
            by_locator[(source, key)].append(item)
            by_old_id[(source, legacy_id("agris", upstream))].append(item)
        elif source == "CrawledWeb":
            by_locator[(source, path.replace("\\", "/"))].append(item)
            by_old_id[(source, "fb-" + link["source_hash"][:16])].append(item)
        else:
            for pool_id in sample_qa[(link["source"], Path(path).name, upstream)]:
                by_old_id[(source, legacy_id("qa", pool_id))].append(item)
    old_counts, joins, transitions, examples = Counter(), Counter(), Counter(), defaultdict(list)
    for row in original:
        source = SOURCE_NAMES[row["source"]]
        old_counts[(source, row["status"])] += 1
        locator = row.get("upstream_locator", "").replace("\\", "/")
        matches = by_locator[(source, locator)] if locator else []
        if not matches:
            matches = by_old_id[(source, row["record_id"])]
        if len(matches) != 1:
            joins["ambiguous" if matches else "unresolved"] += 1
            continue
        joins["resolved_unique_locator_or_id"] += 1
        item = matches[0]
        key = (source, row["status"], item["state"], ";".join(item["reason_codes"]) or "candidate_pending_factual_review")
        transitions[key] += 1
        if len(examples[key]) < 3:
            examples[key].append({"legacy_record_id": row["record_id"], "new_record_id": item["record_id"],
                                  "new_locator_key": item["locator_key"]})
    db.close()
    if sum(old_counts.values()) != 20000 or sum(new_counts.values()) != 20000:
        raise ValueError("frozen calibration membership count changed")
    return {"scope": "frozen_first_batch_rule_comparison_not_factual_review", "old_run": old_run, "new_run": new_run,
            "sample_sha256": file_hash(sample_path), "old_ledger_sha256": file_hash(old_path),
            "old_counts": [{"source": s, "state": t, "count": n} for (s, t), n in sorted(old_counts.items())],
            "new_input_counts": [{"source": s, "state": t, "count": n} for (s, t), n in sorted(new_counts.items())],
            "join_audit": dict(joins),
            "legacy_qa_id_collisions": qa_id_collisions(sample),
            "transitions": [{"source": k[0], "old_state": k[1], "new_state": k[2], "new_reason_codes": k[3],
                             "count": n, "examples_without_text": examples[k]} for k, n in sorted(transitions.items())],
            "human_review": "not_performed", "false_rejection_or_retention_rate": "not_measured",
            "interpretation": ["States describe engineering rules, not agricultural correctness.",
                               "Metadata is discovery-only; high risk and unsupported languages require review.",
                               "Historical duplicate IDs are ambiguous and never force a new gold reference.",
                               "Per-source counts include every physical frozen input, including failed conversion."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--old-run", default="fb-20261007-a02be4f")
    p.add_argument("--new-run", default="cal-20261008-v3")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    for value in (args.old_run, args.new_run):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,100}", value):
            raise ValueError("invalid run ID")
    result = audit(args.root.resolve(), args.old_run, args.new_run)
    if args.out.exists():
        raise ValueError("comparison output already exists; use a new path")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"join_audit": result["join_audit"], "frozen_inputs": 20000}, ensure_ascii=False))


if __name__ == "__main__":
    main()
