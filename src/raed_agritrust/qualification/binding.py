"""Baseline snapshot binding: the qualification run is pinned to a verified snapshot.

The completed ``full-20261008-v3`` snapshot is immutable. Small and medium
files are re-hashed here so any silent mutation fails the run before any
downstream stage writes state. Large files are recorded from the baseline
dataset manifest with their audited hashes; a full re-hash of the 145 GiB
snapshot is available through ``data-unify --verify-only`` and is not
repeated inside every qualification stage.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..data_pipeline.contract import file_hash

# Files up to this size are re-hashed during binding (bytes).
VERIFY_INLINE_MAX_BYTES = 250_000_000


def check_baseline(root: Path, cfg: dict) -> dict:
    base_dir = root / cfg["baseline_run"]["processed_root"] / cfg["baseline_run"]["run_id"]
    completed_path = base_dir / "COMPLETED"
    if not completed_path.exists():
        raise ValueError(f"baseline snapshot has no COMPLETED marker: {completed_path}")
    completed = json.loads(completed_path.read_text(encoding="utf-8"))
    manifest_path = base_dir / "dataset_manifest.json"
    actual_manifest_hash = file_hash(manifest_path)
    if actual_manifest_hash != completed["dataset_manifest_sha256"]:
        raise ValueError("baseline dataset_manifest.json hash mismatch against COMPLETED marker")
    run_manifest = json.loads((base_dir / "run_manifest.json").read_text(encoding="utf-8"))
    if completed.get("run_manifest_sha256") and file_hash(base_dir / "run_manifest.json") != completed["run_manifest_sha256"]:
        raise ValueError("baseline run_manifest.json hash mismatch against COMPLETED marker")
    if run_manifest.get("status") != "processing_completed_acceptance_blocked":
        raise ValueError(f"unexpected baseline status {run_manifest.get('status')!r}")

    dataset = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified, manifest_only = [], []
    for key, entry in sorted(dataset["files"].items()):
        path = root / entry["path"]
        if entry["role"] == "formal":
            # Empty formal exports are verified by hash like everything else.
            pass
        if not path.exists():
            raise ValueError(f"baseline file missing on disk: {entry['path']}")
        if path.stat().st_size != entry["bytes"]:
            raise ValueError(f"baseline file size mismatch: {entry['path']}")
        if entry["bytes"] <= VERIFY_INLINE_MAX_BYTES:
            if file_hash(path) != entry["sha256"]:
                raise ValueError(f"baseline file sha256 mismatch: {entry['path']}")
            verified.append(entry["path"])
        else:
            manifest_only.append(entry["path"])
    return {
        "baseline_run": cfg["baseline_run"]["run_id"],
        "baseline_status": run_manifest["status"],
        "dataset_manifest_sha256": actual_manifest_hash,
        "baseline_formal_counts": dataset["formal_counts"],
        "baseline_scope": dataset["scope"],
        "verified_inline_files": verified,
        "manifest_bound_files": manifest_only,
        "verify_inline_max_bytes": VERIFY_INLINE_MAX_BYTES,
    }
