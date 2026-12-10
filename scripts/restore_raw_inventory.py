#!/usr/bin/env python3
"""Restore exact raw files from the approved sources in a private checkout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from freeze_raw_inventory import compare, family

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.dashboard.pipeline_download import coverage
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.raw_recovery import frozen_plan, restore, verify_frozen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--plan-only", action="store_true")
    actions.add_argument("--verify-only", action="store_true")
    parser.add_argument("--family")
    parser.add_argument("--baseline", type=Path, help="frozen physical JSONL for full path/size/hash comparison")
    parser.add_argument("--report", type=Path, help="write detailed plan verification to this new JSON file")
    args = parser.parse_args()
    if args.baseline and (args.family or args.plan_only or not args.report):
        parser.error("--baseline requires --report and a full inventory run")
    if args.report and args.report.exists():
        parser.error("choose a new report path")
    comparison = None
    if args.baseline:
        comparison = args.report.with_name(args.report.stem + "-physical.jsonl")
        if comparison.exists() or comparison.with_suffix(".summary.json").exists():
            parser.error("choose a report name without an existing physical comparison")
        if file_hash(args.baseline) != coverage(ROOT)["physical_manifest_sha256"]:
            parser.error("baseline does not match the frozen physical inventory SHA-256")
    plan, hosts = frozen_plan(ROOT)
    if args.family:
        scope = coverage(ROOT)["families"].get(args.family)
        if not scope or not scope.get("baseline_files"):
            parser.error("source family is not present in the physical inventory")
        hosts = {host: [obj for obj in objects if family(obj["path"]) == args.family]
                 for host, objects in hosts.items()}
        plan["objects"] = [obj for obj in plan["objects"] if family(obj["path"]) == args.family]
        plan["archives"] = [bundle for bundle in plan["archives"]
                            if family(bundle["archive"]["path"]) == args.family]
        plan["blocked_count"] = scope["baseline_files"] - len(plan["objects"])
    summary = {
        "family": args.family, "configured_files": len(plan["objects"]),
        "configured_bytes": sum(obj["expected_bytes"] for obj in plan["objects"]),
        "missing_recipes": plan["blocked_count"],
        "baseline_sha256": coverage(ROOT)["physical_manifest_sha256"],
    }
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    if args.plan_only:
        return 0
    if not args.verify_only:
        restore(ROOT, plan, hosts)
    result = verify_frozen(ROOT, plan)
    status = None
    if comparison:
        comparison.parent.mkdir(parents=True, exist_ok=True)
        status = compare(ROOT, args.baseline, comparison)
    summary.update(verified=result["verified"], failed=result["failed"],
                   physical_comparison_passed=status == 0 if status is not None else None)
    if args.report:
        atomic_json(args.report, {**summary, "verification": result})
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if result["ok"] and status in {None, 0} else 2


if __name__ == "__main__":
    raise SystemExit(main())
