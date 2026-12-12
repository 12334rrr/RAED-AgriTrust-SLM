#!/usr/bin/env python3
"""Clean pinned original data and build the local project knowledge release."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.project_knowledge import Knowledge, STAT_FIELDS, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build").add_argument("--run-id", required=True)
    commands.add_parser("prepare-documents").add_argument("--run-id", required=True)
    commands.add_parser("audit-archives")
    commands.add_parser("dashboard-task").add_argument("task_id")
    commands.add_parser("verify")
    commands.add_parser("summary")
    commands.add_parser("query").add_argument("text")
    statistics = commands.add_parser("statistics")
    statistics.add_argument("dataset")
    for field in STAT_FIELDS:
        statistics.add_argument("--" + field)
    food = commands.add_parser("food")
    food.add_argument("fdc_id", type=int)
    food.add_argument("--edition", default="")
    args = parser.parse_args()
    if args.command == "dashboard-task":
        from raed_agritrust.project_tasks import run

        run(args.root.resolve(), args.task_id)
        return 0
    if args.command == "audit-archives":
        from raed_agritrust.project_tasks import audit

        result = audit(args.root.resolve())
    elif args.command == "build":
        result = build(args.root, args.run_id)
        result = {key: result[key] for key in ("run_id", "inventory_status", "reference_cards", "statistical_observations", "skipped_inputs")}
    elif args.command == "prepare-documents":
        from raed_agritrust.project_documents import prepare_documents

        result = prepare_documents(args.root, args.run_id)
    else:
        knowledge = Knowledge(args.root)
        if args.command == "verify":
            result = {"run_id": knowledge.manifest["run_id"], "verified_outputs": knowledge.verify()}
        elif args.command == "summary":
            result = knowledge.summary()
        elif args.command == "query":
            result = knowledge.query(args.text)
        elif args.command == "food":
            result = knowledge.food(args.fdc_id, args.edition)
        else:
            result = knowledge.statistics(args.dataset, {key: getattr(args, key) for key in STAT_FIELDS})
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
