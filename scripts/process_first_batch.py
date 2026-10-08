"""Reprocess the frozen first batch with the corrected unified pipeline.

The historical batch is never overwritten. New runs reconstruct membership
against frozen raw files and write CALIBRATION_COMPLETED, not full COMPLETED.
Inventory/sample artifacts from 2026-10-07 remain immutable diagnostic evidence.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from raed_agritrust.data_pipeline.pipeline import run


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=Path("configs/data-full-unification.json"))
    p.add_argument("--sample-manifest", type=Path, default=Path("data/quarantine/first-batch/fb-20261007-a02be4f/sample_manifest.json"))
    p.add_argument("--run-id", required=True)
    p.add_argument("--stage", choices=("all", "inventory", "process", "report"), default="all")
    p.add_argument("--limit", type=int)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    stage = "all" if args.stage in ("all", "process") else args.stage
    result = run(REPO, args.config, args.run_id, stage=stage, resume=args.resume,
                 dry_run=args.dry_run, limit=args.limit, sample_manifest=args.sample_manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
