"""Execute an explicit zero-spend public asset plan and save process exit status."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from raed_agritrust.acquisition import Queue
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.worldbank import WorldBankCurlQueue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    queue_type = WorldBankCurlQueue if plan.get('transport', {}).get('kind') == 'worldbank-system-curl' else Queue
    queue = queue_type(args.root, plan)
    if args.dry_run:
        print(json.dumps(queue.dry_run(), indent=2))
        return 0
    exit_code = 1
    try:
        result = queue.run()
        print(json.dumps({k:v for k,v in result.items() if k!='objects'}, indent=2), flush=True)
        exit_code = 0
        return 0
    finally:
        atomic_json(queue.directory/'_exit.json', {'exit_code':exit_code,'finished_at':now()})

if __name__ == '__main__':
    raise SystemExit(main())
