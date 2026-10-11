"""构建 dashboard 原始数据扩展清单（只追加层）+ CropDP XLS → JSONL 转换。

CLAUDE.md 规则：新下载数据处理后须在 dashboard 前端可浏览。
产物：data/manifests/dashboard-raw-extensions.json（bytes/mtime 冻结登记）。
隔离/评测来源在 dataset 名称中显式标注。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from _acquire_common import log_setup, now_iso  # noqa: E402


def convert_cropdp(logger) -> Path:
    src_dir = REPO / "data/raw/external/cropdp-kg"
    out = src_dir / "entities.jsonl"
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for xls in sorted(src_dir.glob("data*.xls")):
            df = pd.ExcelFile(xls).parse(0)
            for _, row in df.iterrows():
                rec = {k: (None if pd.isna(v) else str(v)) for k, v in row.items()}
                rec["_part"] = xls.stem
                rec["_rights_status"] = "quarantine_license_unknown"
                rec["_source_id"] = "github-cropdp-kg"
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
    logger.info("cropdp entities.jsonl rows=%d", n)
    return out


def freeze_entry(root: Path, path: str, dataset: str, adapter: str,
                 parsed_records: int | None, source_id: str) -> dict:
    p = (root / path).resolve()
    stat = p.stat()
    return {"role": "primary", "dataset": dataset, "path": path, "adapter": adapter,
            "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns,
            "parsed_records": parsed_records, "source_id": source_id,
            "registered_at": now_iso()}


def main() -> int:
    logger = log_setup("build_dashboard_raw_extensions", REPO / "data/interim/acquire-20261011-01/logs")
    cropdp = convert_cropdp(logger)

    def count_jsonl(p: Path) -> int:
        return sum(1 for _ in p.open(encoding="utf-8"))

    entries = [
        freeze_entry(REPO, "data/raw/standards/aqsc/adi_table.jsonl",
                     "标准-农药ADI(NYT2874-2025)", "jsonl",
                     count_jsonl(REPO / "data/raw/standards/aqsc/adi_table.jsonl"),
                     "aqsc-standard-NYT2874-2025-adi"),
        freeze_entry(REPO, "data/raw/external/chinapesticide/announcements.jsonl",
                     "农药登记公告(chinapesticide)", "jsonl",
                     count_jsonl(REPO / "data/raw/external/chinapesticide/announcements.jsonl"),
                     "chinapesticide-announcements"),
        freeze_entry(REPO, "data/raw/external/openstd/agri_standards_catalog.jsonl",
                     "国标目录-涉农(openstd)", "jsonl",
                     count_jsonl(REPO / "data/raw/external/openstd/agri_standards_catalog.jsonl"),
                     "openstd-agri-catalog"),
        freeze_entry(REPO, "data/raw/external/cropdp-kg/entities.jsonl",
                     "CropDP-KG病虫害知识[隔离:许可未知]", "jsonl",
                     count_jsonl(cropdp), "github-cropdp-kg"),
        freeze_entry(REPO, "data/raw/external/agribench/train-0000-of-0001.parquet",
                     "AgriBench评测[评测侧-非知识库]", "mxode",
                     None, "hf-agribench-eval"),
        freeze_entry(REPO, "data/raw/external/nongzhi/search_results.jsonl",
                     "农知系统-农业领域检索[受限:©农科院信息所]", "jsonl",
                     count_jsonl(REPO / "data/raw/external/nongzhi/search_results.jsonl"),
                     "nongzhi-nais-search"),
    ]
    out = REPO / "data/manifests/dashboard-raw-extensions.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"schema_version": "dashboard-raw-extensions-v1",
                               "generated_at": now_iso(), "files": entries},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"manifest": str(out), "entries": len(entries),
                      "files": [e["path"] for e in entries]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
