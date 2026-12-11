#!/usr/bin/env python3
"""Fetch, restore or verify the frozen defense inventories."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.acquisition import Queue
from raed_agritrust.dashboard.pipeline_download import build_plan, verify_plan
from raed_agritrust.dashboard.raw_display import MAX_METADATA_BYTES, pmc_fields
from raed_agritrust.dashboard.registration import raw_path, register_restoration
from raed_agritrust.data_pipeline.inventory import atomic_json

BASELINE = Path("configs/acquisition/defense-demo-baseline-20261211.json")
PMC_BASELINE = Path("configs/acquisition/defense-pmc-preview-20261211.tsv")
PMC_ORIGIN = "https://pmc-oa-opendata.s3.amazonaws.com/metadata/"


def matched_bytes(path, row):
    with path.open("rb") as handle:
        body = handle.read(row["bytes"] + 1)
    if len(body) != row["bytes"] or sha256(body).hexdigest() != row["sha256"]:
        raise ValueError("字节数或 SHA-256 与冻结版不一致。")
    return body


def import_original(source_root, target, row):
    """Copy a verified original without replacing an existing target."""
    body = matched_bytes(raw_path(source_root, row["path"]), row)
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="wb", prefix="_sync-", suffix=".tmp", dir=target.parent) as temp:
        temp.write(body)
        temp.flush()
        os.link(temp.name, target)


def pmc_previews(rows, args):
    results = []
    for row in rows:
        note = ""
        matched = False
        try:
            target = raw_path(ROOT, row["path"])
            if not 0 < row["bytes"] <= MAX_METADATA_BYTES:
                raise ValueError("PMC 原件的登记长度超出允许范围。")
            if not args.verify_only and not target.exists() and args.from_approved_root:
                import_original(args.from_approved_root, target, row)
            pmc_fields(matched_bytes(target, row), target)
            if not args.verify_only:
                register_restoration(ROOT, {
                    "path": row["path"], "source_id": "pmc-oa-s3-metadata",
                    "dataset": "PMC元数据[非知识正文]", "parsed_records": None, "adapter": "file_asset",
                    "display": True, "version": "defense-pmc-preview-20261211",
                    "upstream": PMC_ORIGIN + target.name, "expected_sha256": row["sha256"],
                })
            matched = True
        except (OSError, ValueError) as error:
            note = str(error) if isinstance(error, ValueError) else type(error).__name__
        results.append({**row, "ok": matched, "note": note})
    return results


def demo_originals(rows, args):
    plans = [build_plan(ROOT, row["source"], selected=(row["object"],), frozen=row)[1] for row in rows]
    results = []
    for row, plan in zip(rows, plans):
        target = raw_path(ROOT, row["path"])
        result = verify_plan(ROOT, plan)["items"][0]
        message = ""
        if not args.verify_only:
            if target.exists() and not result["ok"]:
                message = "现有文件与冻结版不同，文件已保留。可在干净检出中重试。"
            else:
                try:
                    if not target.exists() and args.from_approved_root:
                        import_original(args.from_approved_root, target, row)
                    queue = Queue(ROOT, plan)
                    outcome = queue.run()
                    if outcome["status"] != "snapshot_complete":
                        message = "源站暂不可用或版本不匹配。"
                    else:
                        queue.register(plan["objects"][0])
                except (OSError, ValueError) as error:
                    message = f"{type(error).__name__}: {error}"
                result = verify_plan(ROOT, plan)["items"][0]
        for key in ("absolute_path", "max_bytes", "dataset"):
            result.pop(key, None)
        result.update(source=row["source"], note=message)
        if message:
            result["ok"] = False
        results.append(result)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="只校验已有原件，不联网")
    parser.add_argument("--pmc-preview", action="store_true", help="核对并登记原看板的 5,200 条 PMC 元数据")
    parser.add_argument("--from-approved-root", type=Path,
                        help="内含 data/raw 的团队已授权目录，从中复制缺少的冻结原件")
    parser.add_argument("--report", type=Path, help="保存逐项核验结果")
    args = parser.parse_args()
    if args.verify_only and args.from_approved_root:
        parser.error("--verify-only 不复制文件")
    if args.from_approved_root:
        args.from_approved_root = args.from_approved_root.resolve()
        if not (args.from_approved_root / "data/raw").is_dir():
            parser.error("授权目录缺少 data/raw")
    if args.pmc_preview:
        name = "defense-pmc-preview-20261211"
        with (ROOT / PMC_BASELINE).open(encoding="utf-8", newline="") as handle:
            rows = [{**row, "bytes": int(row["bytes"])} for row in csv.DictReader(handle, delimiter="\t")]
        if len(rows) != 5200:
            parser.error("PMC 浏览清单必须含 5,200 条")
    else:
        manifest = json.loads((ROOT / BASELINE).read_text(encoding="utf-8"))
        rows = manifest["files"]
        name = manifest["baseline"]
        if manifest["schema"] != "defense-inventory-baseline-v1":
            parser.error("演示基线无效")
    if not rows or len({row["path"] for row in rows}) != len(rows):
        parser.error("对齐清单为空或有重复路径")
    results = pmc_previews(rows, args) if args.pmc_preview else demo_originals(rows, args)
    summary = {
        "baseline": name, "expected_files": len(rows),
        "matched_files": sum(item["ok"] for item in results),
        "expected_bytes": sum(row["bytes"] for row in rows), "files": results,
    }
    if args.report:
        atomic_json(args.report, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0 if summary["matched_files"] == summary["expected_files"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
