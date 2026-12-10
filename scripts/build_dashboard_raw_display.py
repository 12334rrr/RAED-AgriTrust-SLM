#!/usr/bin/env python3
"""Freeze public PMC identifier previews for the local dashboard."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from raed_agritrust.dashboard.raw_display import (
    DISPLAY_MANIFEST, DISPLAY_SCHEMA, MAX_METADATA_BYTES, historical_entries, pmc_fields,
)
from raed_agritrust.dashboard.registration import raw_path
from raed_agritrust.data_pipeline.inventory import atomic_json, now


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--count", type=int, default=5200)
    args = parser.parse_args()
    if args.count <= 0:
        parser.error("--count must be positive")
    root = args.root.resolve()
    registered = historical_entries(root)
    previews, seen = {}, set()
    for rel, entry in sorted(registered.items()):
        if (entry.get("source_id") != "pmc-oa-s3-metadata"
                or not rel.startswith("data/raw/external/pmc/")
                or not 0 < entry.get("bytes", 0) <= MAX_METADATA_BYTES
                or not entry.get("sha256")):
            continue
        try:
            path = raw_path(root, rel)
            before = path.stat()
            if (before.st_size, before.st_mtime_ns) != (entry["bytes"], entry["mtime_ns"]):
                continue
            with path.open("rb") as stream:
                body = stream.read(MAX_METADATA_BYTES + 1)
            fields = pmc_fields(body, path)
            sha = hashlib.sha256(body).hexdigest()
            after = path.stat()
        except (OSError, ValueError):
            continue
        if (fields["pmcid"] in seen or sha != entry["sha256"] or (before.st_ino, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_ino, after.st_mtime_ns, after.st_ctime_ns)):
            continue
        seen.add(fields["pmcid"])
        previews[rel] = {
            "kind": "pmc-fields", "bytes": before.st_size, "mtime_ns": before.st_mtime_ns,
            "sha256": sha, "source_id": entry["source_id"],
        }
        if len(previews) == args.count:
            break
    if len(previews) < args.count:
        print(json.dumps({"published": False, "verified": len(previews), "requested": args.count}))
        return 2
    manifest = root / DISPLAY_MANIFEST
    atomic_json(manifest, {"schema": DISPLAY_SCHEMA, "generated_at": now(), "entries": previews})
    manifest.chmod(0o600)
    print(json.dumps({"published": True, "verified": len(previews), "manifest": DISPLAY_MANIFEST}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
