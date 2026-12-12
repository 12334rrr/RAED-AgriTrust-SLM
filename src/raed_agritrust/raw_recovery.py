"""Replay frozen raw assets directly from their approved public origins."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
from urllib.parse import urlsplit

from .acquisition import Queue, SCHEMA, checked_url, lease
from .dashboard.pipeline_download import build_restore_plan, coverage, verify_plan
from .dashboard.registration import raw_path, register_restoration
from .data_pipeline.contract import digest, file_hash

PMC_HOST = "pmc-oa-opendata.s3.amazonaws.com"
PMC_ENTRY = "https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/"
PMC_META = re.compile(r"PMC\d+\.\d+\.json")
PMC_XML = re.compile(r"PMC\d+\.\d+\.xml")
SHA256 = re.compile(r"[0-9a-f]{64}")
MD5 = re.compile(r"[0-9a-f]{32}")
RIGHTS = {purpose: "yes" if purpose == "download" else "unknown"
          for purpose in ("download", "index", "train", "distill", "redistribute", "external_teacher")}
BATCH_SIZE = 128


def pmc_objects(root: Path, *, check_local_paths: bool = True) -> tuple[dict, list[dict]]:
    directory = root / "configs/acquisition/pmc-frozen-20261211"
    lock = directory / "objects.tsv"
    receipt = json.loads((directory / "receipt.json").read_text(encoding="utf-8"))
    if (receipt["baseline_sha256"] != coverage(root)["physical_manifest_sha256"]
            or file_hash(lock) != receipt["lock_sha256"]):
        raise ValueError("PMC object list does not match its frozen receipt")
    objects = {}
    with lock.open(encoding="utf-8", newline="") as handle:
        for path, size, sha, key, md5, license_code in csv.reader(handle, delimiter="\t", strict=True):
            target = Path(path)
            parts = target.parts
            if (len(parts) != 7 or parts[:4] != ("data", "raw", "external", "pmc")
                    or path != target.as_posix() or '..' in parts or '\\' in path
                    or (check_local_paths and raw_path(root, path) != root / target)
                    or path in objects or not SHA256.fullmatch(sha) or not MD5.fullmatch(md5)):
                raise ValueError("invalid or duplicate frozen PMC path or checksum")
            filename = target.name
            if (parts[5] == "metadata" and PMC_META.fullmatch(filename)
                    and key == f"metadata/{filename}" and license_code == "-"):
                kind, source_id, dataset, limit = (
                    "json", "pmc-oa-s3-metadata", "PMC 固定版本原始元数据", 1 << 20)
            elif (parts[5] == "xml" and PMC_XML.fullmatch(filename)
                  and key == f"{target.stem}/{filename}" and license_code in {"CC BY", "CC0"}):
                kind, source_id, dataset, limit = (
                    "jats", "pmc-oa-s3-fulltext", "PMC 固定版本开放全文", 32 << 20)
            else:
                raise ValueError("PMC path, upstream version or article license is invalid")
            size = int(size)
            if not 0 < size <= limit:
                raise ValueError("PMC asset size is outside its reviewed bounds")
            obj = {
                "object_id": hashlib.sha256(path.encode()).hexdigest()[:24],
                "path": path, "url": f"https://{PMC_HOST}/{key}", "format": kind,
                "expected_bytes": size, "expected_sha256": sha, "expected_md5": md5,
                "max_bytes": size, "source_id": source_id, "dataset": dataset,
                "rights": RIGHTS, "allowed_hosts": [PMC_HOST], "expanded_max_bytes": 32 << 20,
                "dashboard_version": receipt["inventory_release"], "dashboard_preview": False,
            }
            if kind == "jats":
                obj["license_name"] = license_code
            objects[path] = obj
    if len(objects) != receipt["objects"] or sum(o["expected_bytes"] for o in objects.values()) != receipt["bytes"]:
        raise ValueError("PMC object counts or byte total do not match receipt")
    sources = {sid: {"source_id": sid, "official_entry_url": PMC_ENTRY,
                     "status": "eligible_for_download"}
               for sid in ("pmc-oa-s3-metadata", "pmc-oa-s3-fulltext")}
    return sources, list(objects.values())


def benchmark_archives(root: Path) -> dict:
    config = root / "configs/acquisition/frozen-source-verified-20261211/benchmark-archives.json"
    data = json.loads(config.read_text(encoding="utf-8"))
    if data["baseline_sha256"] != coverage(root)["physical_manifest_sha256"]:
        raise ValueError("benchmark archives refer to a different physical inventory")
    for bundle in data["bundles"]:
        archive = bundle["archive"]
        member_directory = bundle["member_directory"]
        if (archive["rights"]["download"] != "yes" or archive["format"] != "gzip"
                or archive["expected_bytes"] <= 0 or archive["allowed_hosts"] != ["codeload.github.com"]):
            raise ValueError("benchmark archive is outside its reviewed download scope")
        for obj in [archive, *bundle["members"]]:
            raw_path(root, obj["path"])
            if not SHA256.fullmatch(obj["expected_sha256"]) or obj["expected_bytes"] < 0:
                raise ValueError("invalid benchmark object size or fingerprint")
        for member in bundle["members"]:
            if (member["member_of"] != archive["path"]
                    or not member["path"].startswith(f"data/raw/{member_directory}/")):
                raise ValueError("benchmark member outside its frozen archive directory")
    return data


def frozen_plan(root: Path) -> tuple[dict, dict]:
    _, standard = build_restore_plan(root)
    sources = {entry["source_id"]: entry for entry in standard["sources"]}
    targets = {obj["path"]: obj for obj in standard["objects"]}
    bulk_sources, bulk_objects = pmc_objects(root)
    for sid, entry in bulk_sources.items():
        sources.setdefault(sid, entry)
    benchmarks = benchmark_archives(root)
    sources.update({source["source_id"]: source for source in benchmarks["sources"]})
    archive_objects = [bundle["archive"] for bundle in benchmarks["bundles"]]
    member_objects = [member for bundle in benchmarks["bundles"] for member in bundle["members"]]
    for obj in [*bulk_objects, *archive_objects, *member_objects]:
        if obj["path"] in targets:
            raise ValueError("raw restore plans overlap")
        targets[obj["path"]] = obj
    baseline = coverage(root)
    by_host = defaultdict(list)
    for obj in targets.values():
        if "member_of" in obj:
            continue
        checked_url(obj["url"], obj["allowed_hosts"])
        by_host[urlsplit(obj["url"]).hostname].append(obj)
    plan = {**standard, "sources": list(sources.values()), "objects": list(targets.values()),
            "archives": benchmarks["bundles"],
            "blocked_count": baseline["baseline_files"] - len(targets)}
    if (plan["blocked_count"] < 0
            or sum(o["expected_bytes"] for o in targets.values()) > baseline["baseline_bytes"]):
        raise ValueError("raw recovery exceeds the frozen inventory")
    return plan, dict(by_host)


def replay_host(root: Path, plan: dict, objects: list[dict]) -> None:
    """Keep a single queue active per origin, with bounded checkpoint size."""
    for start in range(0, len(objects), BATCH_SIZE):
        batch = objects[start:start + BATCH_SIZE]
        source_ids = {obj["source_id"] for obj in batch}
        maximum = max(obj["max_bytes"] for obj in batch)
        subplan = {
            "schema_version": SCHEMA, "spend_cap": 0, "dashboard_snapshot": True,
            "allowed_hosts": sorted({host for obj in batch for host in obj["allowed_hosts"]}),
            "sources": [source for source in plan["sources"] if source["source_id"] in source_ids],
            "reserve_bytes": plan["reserve_bytes"] + maximum,
            "expanded_max_bytes": plan["expanded_max_bytes"],
            "min_interval_seconds": plan["min_interval_seconds"],
            "timeout_seconds": plan["timeout_seconds"],
            "max_attempts": 2, "max_requests": 2 * len(batch),
            "max_transfer_bytes": 2 * sum(obj["max_bytes"] for obj in batch),
            "objects": batch,
        }
        subplan["run_id"] = f"raw-frozen-{digest(subplan)[:20]}"
        result = Queue(root, subplan).run()
        if any(row["state"] == "blocked_access" or row["error"] in {"HTTP 429", "HTTP 503"}
               for row in result["objects"]):
            return


def _origin_groups(by_host: dict) -> list[list[dict]]:
    groups = []
    for objects in by_host.values():
        if not objects:
            continue
        hosts = {host for obj in objects for host in obj["allowed_hosts"]}
        group = list(objects)
        independent = []
        for existing_hosts, existing in groups:
            if hosts.isdisjoint(existing_hosts):
                independent.append((existing_hosts, existing))
            else:
                hosts.update(existing_hosts)
                group.extend(existing)
        groups = [*independent, (hosts, group)]
    return [objects for _, objects in groups]


def restore(root: Path, plan: dict, by_host: dict) -> None:
    with ThreadPoolExecutor(max_workers=4) as workers:
        futures = [workers.submit(replay_host, root, plan, objects) for objects in _origin_groups(by_host)]
        for future in futures:
            future.result()
    for bundle in plan["archives"]:
        unpack_raw_members(root, bundle)


def _file_matches(path: Path, spec: dict) -> bool:
    return (path.is_file() and path.stat().st_size == spec["expected_bytes"]
            and file_hash(path) == spec["expected_sha256"])


def unpack_raw_members(root: Path, bundle: dict) -> None:
    archive = bundle["archive"]
    path = raw_path(root, archive["path"])
    if not _file_matches(path, archive):
        return
    targets = {obj["path"].removeprefix("data/raw/"): obj for obj in bundle["members"]}
    with tarfile.open(path, mode="r:gz") as container:
        for tar_info in container:
            spec = targets.pop(tar_info.name, None)
            if spec is None:
                continue
            if not tar_info.isfile() or tar_info.size != spec["expected_bytes"]:
                raise ValueError("archive member type or size differs from the frozen entry")
            target = raw_path(root, spec["path"])
            key = hashlib.sha256(spec["path"].encode()).hexdigest()
            with lease(root / f"data/interim/acquisition-target-locks/_{key}.lock", wait=True):
                if target.exists() and not _file_matches(target, spec):
                    raise ValueError(f"existing archive member differs from the frozen bytes: {spec['path']}")
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    staging = None
                    try:
                        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as temp:
                            staging = Path(temp.name)
                            with container.extractfile(tar_info) as source:
                                shutil.copyfileobj(source, temp)
                        if not _file_matches(staging, spec):
                            raise ValueError(f"archive member SHA-256 differs: {spec['path']}")
                        staging.replace(target)
                    finally:
                        if staging is not None:
                            staging.unlink(missing_ok=True)
                register_restoration(root, {
                    **spec, "adapter": "file_asset", "display": False, "parsed_records": None,
                    "version": archive["dashboard_version"], "upstream": archive["url"],
                })
    if targets:
        raise ValueError("archive is missing frozen members")


def verify_frozen(root: Path, plan: dict) -> dict:
    direct = {**plan, "objects": [obj for obj in plan["objects"] if "member_of" not in obj]}
    report = verify_plan(root, direct)
    for spec in plan["objects"]:
        if "member_of" not in spec:
            continue
        path = raw_path(root, spec["path"])
        exists = path.is_file()
        size = path.stat().st_size if exists else None
        sha = file_hash(path) if exists else None
        ok = size == spec["expected_bytes"] and sha == spec["expected_sha256"]
        report["items"].append({
            "object_id": spec["object_id"], "path": spec["path"], "format": "archive-member",
            "expected_bytes": spec["expected_bytes"], "expected_sha256": spec["expected_sha256"],
            "actual_bytes": size, "sha256": sha, "ok": ok,
            "errors": [] if ok else ["原始归档成员缺失或指纹不同"],
        })
        report["verified"] += int(ok)
        report["failed"] += int(not ok)
        report["objects"] += 1
        report["expected_bytes"] += spec["expected_bytes"]
        report["actual_bytes"] += size or 0
    report["ok"] = bool(report["objects"]) and not (report["failed"] or report["blocked_count"])
    return report
