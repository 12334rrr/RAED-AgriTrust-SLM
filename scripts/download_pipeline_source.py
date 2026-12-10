#!/usr/bin/env python3
"""Download one committed public acquisition source with the project pipeline.

Examples:
  python scripts/download_pipeline_source.py --list
  python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 --dry-run
  python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 \
      --object notice-25800-20142948
  python scripts/download_pipeline_source.py --source hse-authorisation-notices-20261104-01 \
      --verify-only --report /tmp/hse-verification.json

Every real download is followed by a local verification of byte count, SHA-256 and
format against the committed plan. The script exits non-zero when the runner fails
or any downloaded file fails verification.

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
import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.dashboard.pipeline_download import (  # noqa: E402
    build_plan, catalog, verify_plan,
)


def _write_report(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="列出已登记的可下载来源")
    parser.add_argument("--source", help="configs/acquisition 中的来源 ID")
    parser.add_argument("--object", help="只下载该 object_id；留空则下载来源内全部对象")
    parser.add_argument("--dry-run", action="store_true", help="只预览计划，不发出网络请求")
    parser.add_argument("--verify-only", action="store_true", help="不下载，只校验当前落盘原件")
    parser.add_argument("--report", type=Path, help="把机器可读校验报告写到该路径")
    args = parser.parse_args()
    if args.dry_run and args.verify_only:
        parser.error("--dry-run 与 --verify-only 不能同时使用")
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
    if args.verify_only:
        report = verify_plan(ROOT, plan)
        payload = {"source_id": args.source, "object_id": args.object,
                   "plan": str(plan_path.relative_to(ROOT)), "verification": report}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        if args.report:
            _write_report(args.report, payload)
        return 0 if report["ok"] else 1
    command = [sys.executable, str(ROOT / "scripts" / "run_public_acquisition.py"),
               "--plan", str(plan_path), "--root", str(ROOT)]
    print(json.dumps({"runner": "scripts/run_public_acquisition.py",
                      "plan": str(plan_path.relative_to(ROOT)), "targets": targets},
                     ensure_ascii=False, indent=2), flush=True)
    returncode = subprocess.call(command, cwd=str(ROOT))
    report = verify_plan(ROOT, plan)
    payload = {"runner": "scripts/run_public_acquisition.py", "returncode": returncode,
               "source_id": args.source, "object_id": args.object,
               "plan": str(plan_path.relative_to(ROOT)), "verification": report}
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    if args.report:
        _write_report(args.report, payload)
    return 0 if returncode == 0 and report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
