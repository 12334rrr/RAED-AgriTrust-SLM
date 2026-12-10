#!/usr/bin/env python3
"""Freeze a local, read-only physical inventory. Output stays in controlled storage."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def physical_paths(raw):
    for folder, dirs, names in os.walk(raw):
        dirs.sort()
        for name in sorted(names):
            yield Path(folder) / name
        for name in dirs:
            path = Path(folder) / name
            if path.is_symlink():
                yield path


def stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def fingerprint(path):
    for attempt in range(3):
        try:
            before = path.lstat()
            if not stat.S_ISREG(before.st_mode):
                return None, "non_regular"
            digest = hashlib.sha256()
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
                opened = os.fstat(stream.fileno())
                while block := stream.read(4 * 1024 * 1024):
                    digest.update(block)
                closed = os.fstat(stream.fileno())
            if stamp(before) == stamp(opened) == stamp(closed) == stamp(path.lstat()):
                return {"bytes": before.st_size, "sha256": digest.hexdigest(),
                        "mtime_ns": before.st_mtime_ns, "rescanned": bool(attempt)}, None
        except FileNotFoundError:
            continue
        except OSError as error:
            return None, type(error).__name__
    return None, "changed_during_scan"


def family(rel):
    parts = rel.split("/")[2:]
    lead = parts[0]
    if lead == "external" and len(parts) > 1:
        return parts[1].split("-2026")[0]
    if lead == "pipeline-download" and len(parts) > 1:
        return "hse" if parts[1].startswith("hse-") else parts[1]
    for prefix, name in (("AgMMU", "agmmu"), ("AgriEval", "agrieval"),
                         ("YanPioneer-", "agrieval"), ("The_Crop", "the-crop"),
                         ("RenqiChen-", "the-crop"), ("LIVED", "lived"),
                         ("llmlivestock-", "lived")):
        if lead.startswith(prefix):
            return name
    return lead


def asset_type(rel, group):
    path = Path(rel)
    if path.name.endswith(".part"):
        return "partial"
    if path.name in {".DS_Store", "Thumbs.db", "desktop.ini"} or "__MACOSX" in path.parts:
        return "system"
    if path.name.endswith((".tmp", ".lock", ".part.json")):
        return "temporary"
    if group == "compliance" or path.name.upper().startswith(("LICENSE", "COPYING")):
        return "licence_evidence"
    if path.name.endswith((".zip", ".tar.gz", ".xml.bz2", ".xml.gz", ".csv.gz", ".jsonl.gz")):
        return "archive"
    if group in {"agmmu", "agrieval", "the-crop", "lived"}:
        return "expanded_benchmark_member"
    if path.suffix == ".json" and group in {"pmc", "worldbank", "figshare", "pmc-discovery"}:
        return "metadata_or_response"
    if path.suffix in {".html", ".htm", ".json"}:
        return "page_or_response"
    return "asset_or_local_attachment"


def metadata(root):
    historical = root / "data/manifests/dashboard-raw-extensions.json"
    raw = historical.read_bytes() if historical.is_file() else subprocess.check_output(
        ["git", "show", "HEAD:data/manifests/dashboard-raw-extensions.json"], cwd=root)
    entries = {row["path"]: row for row in json.loads(raw)["files"]}
    candidates = defaultdict(list)
    for path in sorted((root / "configs/acquisition").rglob("*.json")):
        data = json.loads(path.read_text())
        if not isinstance(data, dict) or data.get("schema_version") != "public-acquisition-queue-v1":
            continue
        source = {s["source_id"]: s for s in data["sources"]}
        for spec in data["objects"]:
            item = {**spec, "plan": path.relative_to(root).as_posix(), "version": data["run_id"],
                    "entry": source[spec["source_id"]].get("official_entry_url")}
            candidates[spec["path"]].append(item)
            if path.stem.startswith("hse-authorisation-"):
                replay = f'data/raw/pipeline-download/{path.stem}/{spec["object_id"]}{Path(spec["path"]).suffix}'
                candidates[replay].append(item)
    return entries, candidates, hashlib.sha256(raw).hexdigest()


def classify(rel, physical, historical, candidates):
    group = family(rel)
    kind = asset_type(rel, group)
    old = historical.get(rel, {})
    specs = candidates.get(rel, [])
    exact = [s for s in specs if s["rights"]["download"] == "yes"
             and s.get("expected_sha256") == physical["sha256"]
             and s.get("expected_bytes") in (None, physical["bytes"])]
    spec = (exact or specs or [{}])[0]
    state = "needs_object_provenance"
    if old:
        state = "needs_authorized_version_recipe"
    if specs:
        state = "needs_fixed_version_or_sha256"
    if exact:
        state = "has_sha256_pinned_candidate"
    if kind in {"partial", "temporary", "system"}:
        state = "excluded_" + kind
    return {"path": rel, **physical, "family": group, "type": kind,
            "format": "".join(Path(rel).suffixes[-2:]).lower(),
            "source_id": spec.get("source_id") or old.get("source_id"),
            "object_id": spec.get("object_id"), "upstream": spec.get("url"),
            "upstream_entry": spec.get("entry"), "version": spec.get("version"),
            "registration_sha256": old.get("sha256"),
            "rights": spec.get("rights"), "rights_evidence": spec.get("rights_evidence_refs"),
            "plan": spec.get("plan"), "status": state}


def compare(root, baseline, output):
    frozen = {}
    with baseline.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if "sha256" in row and not row["status"].startswith("excluded_"):
                frozen[row["path"]] = row
    actual = {}
    for path in physical_paths(root / "data/raw"):
        rel = path.relative_to(root).as_posix()
        if asset_type(rel, family(rel)) not in {"partial", "temporary", "system"}:
            actual[rel] = path
    counts = defaultdict(Counter)
    with output.open("x", encoding="utf-8") as stream:
        for rel in sorted(frozen.keys() | actual.keys()):
            old = frozen.get(rel, {})
            new, error = fingerprint(actual[rel]) if rel in actual else (None, "missing")
            group = old.get("family") or family(rel)
            if error:
                state = error
            elif not old:
                state = "extra"
            elif (old["bytes"], old["sha256"]) != (new["bytes"], new["sha256"]):
                state = "changed"
            else:
                state = "matched"
            counts[group][state] += 1
            stream.write(json.dumps({
                "path": rel, "family": group, "format": old.get("format"),
                "baseline_bytes": old.get("bytes"), "baseline_sha256": old.get("sha256"),
                "actual_bytes": (new or {}).get("bytes"), "actual_sha256": (new or {}).get("sha256"),
                "status": state,
            }, ensure_ascii=False) + "\n")
    totals = Counter()
    for group in counts.values():
        totals.update(group)
    result = {"schema": "raw-physical-comparison-v1", "baseline_files": len(frozen),
              "passed": bool(frozen) and totals["matched"] == len(frozen) == len(actual),
              "totals": totals, "families": counts}
    with output.with_suffix(".summary.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    return 0 if result["passed"] else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare", type=Path, help="compare a restored root to this physical JSONL")
    args = parser.parse_args()
    root = args.root.resolve()
    target = args.output.resolve()
    if target.exists():
        parser.error("choose a new output path to preserve the existing snapshot")
    target.parent.mkdir(parents=True, exist_ok=True)
    if args.compare:
        return compare(root, args.compare, target)
    historical, candidates, registry_hash = metadata(root)
    started = timestamp()
    raw = root / "data/raw"
    counts = defaultdict(Counter)
    scanned = set()
    pending = target.with_suffix(".incomplete")
    with pending.open("x", encoding="utf-8") as stream:
        for path in physical_paths(raw):
            rel = path.relative_to(root).as_posix()
            scanned.add(rel)
            physical, error = fingerprint(path)
            row = (classify(rel, physical, historical, candidates) if physical else
                   {"path": rel, "family": family(rel), "status": error})
            row["observed_at"] = timestamp()
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            group = counts[row["family"]]
            group["disk_entries"] += 1
            group["disk_bytes"] += row.get("bytes", 0)
            group[row["status"]] += 1
            group["registry_mapped"] += rel in historical
            group["plan_mapped"] += rel in candidates
            group["has_source_id"] += row.get("source_id") is not None
        stream.flush()
        os.fsync(stream.fileno())
    after = {path.relative_to(root).as_posix() for path in physical_paths(raw)}
    summary = {"schema": "raw-physical-inventory-v1", "started": started, "finished": timestamp(),
               "registry_sha256": registry_hash, "new_paths": sorted(after - scanned),
               "missing_paths": sorted(scanned - after), "families": counts}
    with target.with_suffix(".summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2, sort_keys=True)
    pending.rename(target)


if __name__ == "__main__":
    raise SystemExit(main())
