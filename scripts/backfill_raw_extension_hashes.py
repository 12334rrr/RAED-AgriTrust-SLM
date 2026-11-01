"""Backfill missing ``sha256`` on already-registered raw extension entries.

Some entries entered ``data/manifests/dashboard-raw-extensions.json`` before the
byte+mtime freeze check was enforced, so they carry no digest and cannot be
verified by the dashboard. This script repairs only the digest: it never adds,
removes or re-describes an entry, and it never rewrites ``bytes``/``mtime_ns``.

An entry is repaired only when the file on disk still matches the frozen
``bytes`` and ``mtime_ns``. A mismatching file is reported as ``drifted`` and
left untouched, because silently re-freezing it would launder a changed input.

Usage::

    python scripts/backfill_raw_extension_hashes.py            # report only
    python scripts/backfill_raw_extension_hashes.py --apply    # write changes
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.dashboard.registration import SCHEMA, raw_path


def backfill(root: Path, *, apply: bool = False) -> dict:
    root = root.resolve()
    manifest = root / "data/manifests/dashboard-raw-extensions.json"
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    if payload.get("schema_version") != SCHEMA:
        raise ValueError("unsupported raw extension manifest")

    repaired: list[str] = []
    drifted: list[dict] = []
    missing: list[str] = []
    for entry in payload["files"]:
        if entry.get("sha256"):
            continue
        rel = entry["path"]
        try:
            path = raw_path(root, rel)
        except ValueError as exc:
            missing.append(rel)
            drifted.append({"path": rel, "reason": f"invalid_path: {exc}"})
            continue
        if not path.is_file():
            missing.append(rel)
            drifted.append({"path": rel, "reason": "file_missing"})
            continue
        stat = path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (entry.get("bytes"), entry.get("mtime_ns")):
            drifted.append({
                "path": rel,
                "reason": "frozen_size_or_mtime_changed",
                "frozen": [entry.get("bytes"), entry.get("mtime_ns")],
                "actual": [stat.st_size, stat.st_mtime_ns],
            })
            continue
        entry["sha256"] = file_hash(path)
        repaired.append(rel)

    if apply and repaired:
        payload["generated_at"] = now()
        atomic_json(manifest, payload)
    return {
        "applied": apply and bool(repaired),
        "entries": len(payload["files"]),
        "missing_before": len(repaired) + len(drifted),
        "repaired": len(repaired),
        "drifted": len(drifted),
        "drift_detail": drifted[:20],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--apply", action="store_true", help="write the repaired digests")
    args = parser.parse_args(argv)
    report = backfill(args.root, apply=args.apply)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
