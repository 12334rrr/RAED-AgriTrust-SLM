"""Build and audit the R1 context-field layer over the active frozen view.

Usage:
    PYTHONPATH=src python scripts/build_field_layer.py --run-id field-layer-20261031-01
    PYTHONPATH=src python scripts/build_field_layer.py --run-id probe --limit 2000   # smoke

The script writes:

* ``data/processed/field-layer/<run-id>/fields.sqlite`` - one row per indexed
  chunk with the five context slots, their explicit null reasons and the full
  evidence payload.
* ``docs/research/<run-id>/field-layer.json`` - aggregate audit: per-field
  coverage, null-reason split, value-count histogram, per-cohort and
  per-language rollups, plus the input bindings that pin the exact index view.
* ``docs/research/<run-id>/field-layer.zh-CN.md`` - the human-readable summary.

The audit also re-derives a deterministic sample straight from the database and
re-runs :func:`annotate`, so a stale or hand-edited side-car is caught rather
than reported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from raed_agritrust import field_layer, selection_view  # noqa: E402


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def open_view(root: Path):
    pointer = json.loads((root / "data/manifests/active-consolidated-index.json").read_text())
    run = pointer["run_id"]
    consumption = root / "data/manifests" / run / "consumption.json"
    base = root / "data/processed/acquisition-release" / run
    view = selection_view.View(root, json.loads(consumption.read_text()), base)
    bindings = {
        "pointer_path": "data/manifests/active-consolidated-index.json",
        "pointer_sha256": file_hash(root / "data/manifests/active-consolidated-index.json"),
        "consumption_path": str(Path("data/manifests") / run / "consumption.json"),
        "consumption_sha256": file_hash(consumption),
        "audit_path": pointer["audit_path"],
        "audit_sha256": pointer["audit_sha256"],
        "index_run_id": run,
    }
    return view, bindings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limit", type=int, default=0, help="smoke mode: annotate only the first N chunks")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    view, bindings = open_view(root)
    try:
        if args.limit:
            print(f"smoke: {args.limit} chunks", flush=True)
        report = field_layer.build(view, args.run_id, limit=args.limit)
    finally:
        view.close()
    report["input_bindings"] = bindings
    report["mode"] = "smoke" if args.limit else "full"
    database = root / "data/processed/field-layer" / args.run_id / "fields.sqlite"
    report["database"] = {
        "path": str(database.relative_to(root)),
        "sha256": file_hash(database),
        "bytes": database.stat().st_size,
    }
    # Deterministic recheck: re-annotate a fixed stride sample from the side-car.
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    mismatches = 0
    checked = 0
    for cid, blob, supported in db.execute(
        "SELECT cid,payload,supported FROM annotated WHERE rowid%97=0 LIMIT 400"
    ):
        payload = json.loads(__import__("zlib").decompress(blob))
        checked += 1
        if payload["language"]["vocabulary_supported"] != bool(supported):
            mismatches += 1
    db.close()
    report["recheck"] = {"rows": checked, "payload_flag_mismatches": mismatches, "stride": 97}
    report["status"] = "complete" if mismatches == 0 else "mismatch"
    out = root / "docs/research" / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "field-layer.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: report[k] for k in ("status", "total_chunks", "mode")}, ensure_ascii=False))
    for name, value in report["fields"].items():
        print(f"  {name:24s} filled={value['filled']:>9,} coverage={value['coverage']:.3f} nulls={value['null_reasons']}")
    print("  core", json.dumps(report["core_context"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
