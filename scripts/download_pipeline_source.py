#!/usr/bin/env python3
"""Download one committed public acquisition source with the project pipeline.

Examples:
  python scripts/download_pipeline_source.py --list
  python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 --dry-run
  python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 \
      --object notice-25800-20142948

The script does not fetch URLs from user input. It only selects plans and objects
already committed under configs/acquisition/, then delegates streaming, resume,
verification and raw-asset registration to run_public_acquisition.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.dashboard.pipeline_download import build_plan, catalog  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="列出已登记的可下载来源")
    parser.add_argument("--source", help="configs/acquisition 中的来源 ID")
    parser.add_argument("--object", help="只下载该 object_id；留空则下载来源内全部对象")
    parser.add_argument("--dry-run", action="store_true", help="只预览计划，不发出网络请求")
    args = parser.parse_args()
    if args.list or not args.source:
        print(json.dumps(catalog(ROOT), ensure_ascii=False, indent=2))
        return 0
    plan_path, plan = build_plan(ROOT, args.source, args.object)
    targets = [str((ROOT / str(obj["path"])).resolve()) for obj in plan.get("objects", [])]
    if args.dry_run:
        print(json.dumps({"plan": str(plan_path), "run_id": plan["run_id"],
                          "objects": len(plan.get("objects", [])), "targets": targets},
                         ensure_ascii=False, indent=2))
        return 0
    command = [sys.executable, str(ROOT / "scripts" / "run_public_acquisition.py"),
               "--plan", str(plan_path), "--root", str(ROOT)]
    print(json.dumps({"runner": "scripts/run_public_acquisition.py",
                      "plan": str(plan_path.relative_to(ROOT)), "targets": targets},
                     ensure_ascii=False, indent=2), flush=True)
    return subprocess.call(command, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
