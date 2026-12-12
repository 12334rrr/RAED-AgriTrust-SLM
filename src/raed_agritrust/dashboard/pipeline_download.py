"""Lookboard bridge to the repository's public acquisition pipeline.

The dashboard never exports this module's data from SQLite. A download request
creates a deterministic queue plan from configs/acquisition/*.json and launches
scripts/run_public_acquisition.py, which streams the original asset to disk,
resumes from .part files, verifies bytes/hash and registers the raw asset.

Only plans already committed to the repository can be used. The HTTP layer
passes source/object IDs, never URLs or filesystem paths.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from ..data_pipeline.contract import digest as spec_digest
from .registration import partial_owner, raw_path
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import uuid

SCHEMA = "public-acquisition-queue-v1"
FROZEN_SOURCE_ID = "restore-frozen-inventory"
_SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,90}$")
_SAFE_OBJECT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,120}$")
_ACTIVE = {"queued", "starting", "running", "cancelling"}
_TERMINAL = {"completed", "partial", "failed", "cancelled", "interrupted", "permission_denied", "version_unavailable"}


class PipelineDownloadError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _root(root) -> Path:
    return Path(root).resolve()


@dataclass(frozen=True)
class Source:
    config: Path
    entry: dict
    plan: dict


def _registry(root: Path) -> dict:
    path = root / "configs/acquisition/dashboard-raw-sources.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["schema"] != "dashboard-raw-sources-v1":
        raise PipelineDownloadError("不支持的看板来源注册表。")
    return data["sources"]


def _source_plan(root: Path, source_id: str) -> Source:
    if not _SAFE_ID.fullmatch(source_id):
        raise PipelineDownloadError("来源 ID 不合法。")
    entry = _registry(root).get(source_id)
    if entry is None:
        raise PipelineDownloadError("来源不存在或尚未审核为看板采集计划。")
    base = (root / "configs/acquisition").resolve()
    path = (base / entry["plan"]).resolve()
    if not path.is_relative_to(base):
        raise PipelineDownloadError("采集计划超出注册表范围。")
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan.get("schema_version") != SCHEMA or plan.get("spend_cap") != 0:
        raise PipelineDownloadError("采集计划未通过 schema 或零费用约束检查。")
    return Source(path, entry, plan)


def _objects(source_id: str, source: Source) -> list[dict]:
    result = []
    include = source.entry.get("include")
    for obj in source.plan["objects"]:
        key = obj["object_id"]
        if obj["rights"]["download"] != "yes" or (include is not None and key not in include):
            continue
        item = {**obj, "dashboard_original_path": obj["path"]}
        if source.entry.get("replay"):
            item["path"] = _replay_path(source_id, obj)
        item.update(source.entry.get("pins", {}).get(key, {}))
        if source.entry.get("pinned_only") and not item.get("expected_sha256"):
            continue
        item["dashboard_preview"] = key in source.entry.get("preview", [])
        item["dashboard_version"] = source.plan["run_id"]
        result.append(item)
    return result


def catalog(root) -> dict:
    """Expose only explicitly reviewed, zero-spend plans."""
    root = _root(root)
    items = []
    for source_id in _registry(root):
        source = _source_plan(root, source_id)
        objects = _objects(source_id, source)
        if not objects:
            continue
        names = sorted({obj["dataset"] for obj in objects})
        items.append({
            "id": source_id, "family": source.entry["family"],
            "name": names[0] if len(names) == 1 else "公开原始资产采集批次",
            "description": source.plan.get("access_scope") or source.plan.get("scope") or
                           "限已登记对象与已审核的获取用途。",
            "config": str(source.config.relative_to(root)),
            "run_id": source.plan["run_id"], "hosts": source.plan["allowed_hosts"],
            "entries": sorted({s["official_entry_url"] for s in source.plan["sources"]
                               if s.get("official_entry_url")}),
            "object_count": len(objects),
            "bytes": sum(obj.get("expected_bytes", obj["max_bytes"]) or obj["max_bytes"] for obj in objects),
            "bytes_is_exact": all(obj.get("expected_bytes") is not None for obj in objects),
            "object_ids": [obj["object_id"] for obj in objects],
            "demo": source.entry.get("demo"),
            "alignment_release": source.entry.get("alignment_release"),
            "objects": [{"id": obj["object_id"], "path": obj["path"], "format": obj["format"],
                         "source_id": obj["source_id"], "dataset": obj["dataset"], "upstream": obj["url"],
                         "expected_bytes": obj.get("expected_bytes"), "max_bytes": obj["max_bytes"],
                         "pinned": bool(obj.get("expected_sha256"))} for obj in objects],
            "reviewed_previews": {
                obj["path"]: {"sha256": obj["expected_sha256"], "bytes": obj["expected_bytes"],
                              "source_id": obj["source_id"], "mode": obj["dashboard_preview_mode"],
                              "licence": obj["dashboard_licence"], "credit": obj["dashboard_source_title"],
                              "header_row": obj.get("dashboard_csv_header_row", 0),
                              "reading": obj.get("dashboard_reading"),
                              "uses": {key: obj["rights"].get(key, "unknown") for key in ("index", "train")},
                              "upstream": obj["url"]}
                for obj in objects if obj["dashboard_preview"] and obj.get("dashboard_preview_mode")
                in {"text", "table", "pmc-bibliography", "jats-original", "pdf", "zip-members", "png", "jpeg"}
                and obj.get("expected_sha256") and obj.get("expected_bytes") is not None
            },
        })
    return {"schema_version": "pipeline-download-sources-v1", "runner": "scripts/run_public_acquisition.py",
            "storage": "data/raw", "resumable": True, "items": items}


def _ui_run_id(source_id: str, object_id: str | None, seed: str) -> str:
    raw = re.sub(r"[^a-z0-9]+", "-", f"ui-{source_id}-{object_id or ''}-{seed}".lower()).strip("-")
    if len(raw) > 78:
        digest = hashlib.sha256((source_id + (object_id or "") + seed).encode("utf-8")).hexdigest()[:10]
        raw = raw[:78].rstrip("-") + "-" + digest
    value = raw[:90].rstrip("-")
    if not _SAFE_ID.fullmatch(value):
        raise PipelineDownloadError("无法生成合法采集运行 ID。")
    return value


def _replay_path(source_id: str, obj: dict) -> str:
    object_id = str(obj.get("object_id", ""))
    if not _SAFE_OBJECT.fullmatch(object_id):
        raise PipelineDownloadError("对象 ID 不合法，不能生成保存路径。")
    suffix = Path(str(obj.get("path", ""))).suffix.lower()
    if suffix not in {".html", ".htm", ".asset", ".json", ".txt", ".xml", ".gz", ".bz2", ".pdf", ".csv"}:
        suffix = ".bin"
    return f"data/raw/pipeline-download/{source_id}/{object_id}{suffix}"


def build_plan(root, source_id: str, object_id: str | None = None) -> tuple[Path, dict]:
    """Build a deterministic, ID-selected acquisition plan without network access."""
    root = _root(root)
    if source_id == "restore-all" and object_id is None:
        return build_restore_plan(root)
    if source_id == FROZEN_SOURCE_ID:
        baseline = coverage(root)
        if not baseline.get("cli_frozen_inventory", {}).get("configured_files"):
            raise PipelineDownloadError("缺少完整冻结恢复配置。")
        if object_id and object_id not in baseline["families"]:
            raise PipelineDownloadError("此来源族不在冻结库存内。")
        return _save_plan(root, {"frozen_recovery": True, "family": object_id or "",
                                "baseline_sha256": baseline["physical_manifest_sha256"]})
    source = _source_plan(root, source_id)
    objects = _objects(source_id, source)
    if object_id is not None:
        if not _SAFE_OBJECT.fullmatch(object_id):
            raise PipelineDownloadError("对象 ID 不合法。")
        objects = [obj for obj in objects if obj["object_id"] == object_id]
    if not objects:
        raise PipelineDownloadError("当前来源没有符合权限和版本约束的对象。")
    plan = {**source.plan, "objects": objects, "dashboard_snapshot": True}
    seed = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:12]
    plan["run_id"] = _ui_run_id(source_id, object_id, seed)
    budget = sum(obj["max_bytes"] for obj in objects)
    plan["max_transfer_bytes"] = min(plan.get("max_transfer_bytes", budget), budget)
    plan["reserve_bytes"] = min(plan.get("reserve_bytes", 256 << 20), 256 << 20)
    return _save_plan(root, plan)


def _save_plan(root: Path, plan: dict) -> tuple[Path, dict]:
    payload = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    plan_dir = root / "data" / "interim" / "pipeline-download-ui" / "plans"
    plan_dir.mkdir(parents=True, exist_ok=True)
    target = plan_dir / f"{digest[:16]}.json"
    if not target.exists():
        tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
        tmp.write_bytes(payload)
        os.replace(tmp, target)
    return target, plan


def coverage(root: Path) -> dict:
    path = root / "configs/acquisition/dashboard-raw-coverage.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def build_restore_plan(root: Path) -> tuple[Path, dict]:
    """Compose the currently covered portion of the frozen physical inventory."""
    configs = {key: _source_plan(root, key) for key in _registry(root)}
    sources, targets = {}, {}
    report = coverage(root)
    if not report:
        raise PipelineDownloadError("缺少冻结基线覆盖表。")
    excluded = set(report.get("outside_baseline", [])) | set(report.get("known_unavailable", {}))
    for key, source in configs.items():
        if source.entry.get("include_in_restore") is False:
            continue
        sources.update({item["source_id"]: item for item in source.plan["sources"]})
        for obj in _objects(key, source):
            if not obj.get("expected_sha256") or obj.get("expected_bytes") is None:
                continue
            # The known missing replay version is retriable independently. It
            # did not exist in the physical baseline and is not part of restore.
            if obj["path"] in excluded:
                continue
            path = obj["path"]
            old = targets.get(path)
            if old:
                if old["expected_sha256"] != obj["expected_sha256"]:
                    raise PipelineDownloadError("同一路径存在冲突的冻结版本。")
                if not obj["dashboard_preview"] or old["dashboard_preview"]:
                    continue
            targets[path] = {**obj, "dashboard_object_id": obj["object_id"],
                             "allowed_hosts": source.plan["allowed_hosts"],
                             "expanded_max_bytes": source.plan["expanded_max_bytes"]}
    if not targets:
        raise PipelineDownloadError("没有获准的基线恢复对象。")
    if (len(targets) != report["configured_files"] or
            sum(obj["expected_bytes"] for obj in targets.values()) != report["configured_bytes"]):
        raise PipelineDownloadError("恢复计划与冻结覆盖表不一致。")
    plan = {
        "schema_version": SCHEMA, "spend_cap": 0, "dashboard_snapshot": True,
        "blocked_count": report["baseline_files"] - len(targets),
        "allowed_hosts": sorted({h for s in configs.values() for h in s.plan["allowed_hosts"]}),
        "sources": list(sources.values()), "reserve_bytes": 256 << 20,
        "expanded_max_bytes": max(s.plan["expanded_max_bytes"] for s in configs.values()),
        "min_interval_seconds": max(s.plan["min_interval_seconds"] for s in configs.values()),
        "timeout_seconds": max(s.plan["timeout_seconds"] for s in configs.values()),
        "max_attempts": 2, "max_requests": 2 * len(targets),
        "max_transfer_bytes": 2 * sum(o["expected_bytes"] for o in targets.values()),
        "objects": [{**obj, "object_id": hashlib.sha256(path.encode()).hexdigest()[:24]}
                    for path, obj in targets.items()],
    }
    plan["run_id"] = f"ui-restore-{spec_digest(plan)[:16]}"
    return _save_plan(root, plan)


def _part(path: Path, spec: dict, plan: dict) -> Path:
    if plan.get("dashboard_snapshot"):
        return path.with_name(f"{path.name}.{partial_owner(spec)[:16]}.part")
    return path.with_name(path.name + ".part")


def restore_summary(root: Path) -> dict:
    return {**coverage(root), "free_bytes": shutil.disk_usage(root).free}


def frozen_job_path(root: Path, job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", job_id):
        raise PipelineDownloadError("冻结任务 ID 不合法。")
    return root / "data/interim/pipeline-download-ui/frozen-recovery" / job_id


def progress(root, plan: dict) -> dict:
    """Read local target/part sizes; never hashes large files on status polls."""
    root = _root(root)
    targets = []
    downloaded = expected = 0
    for spec in plan.get("objects", []):
        rel = str(spec.get("path", ""))
        path = raw_path(root, rel)
        size = int(spec.get("expected_bytes") or spec.get("max_bytes") or 0)
        part = _part(path, spec, plan)
        if path.is_file():
            local = path.stat().st_size
            state = "verified-or-cached"
        elif part.is_file():
            local = part.stat().st_size
            state = "downloading"
        else:
            local, state = 0, "pending"
        expected += size
        downloaded += min(local, size) if size else local
        targets.append({
            "object_id": str(spec.get("object_id", "")),
            "label": spec.get("dashboard_object_id", spec["object_id"]),
            "path": str(path),
            "relative_path": str(path.relative_to(root)),
            "size": local,
            "expected_size": size or None,
            "size_exact": spec.get("expected_bytes") is not None,
            "part_size": part.stat().st_size if part.is_file() else 0,
            "state": state,
            "dataset": str(spec.get("dataset", "")),
        })
    exact = bool(targets) and all(item["size_exact"] for item in targets)
    percent = round(100 * downloaded / expected, 1) if exact and expected else None
    return {"transferred_bytes": downloaded, "expected_bytes": expected,
            "bytes_is_exact": exact, "percent": percent, "targets": targets}


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_plan(root, plan: dict) -> dict:
    """Verify downloaded raw files against the committed acquisition plan.

    This is intentionally independent of the queue's in-memory status: the bytes on
    disk are authoritative. It performs no network request and never repairs or
    overwrites a file. A non-empty errors list means the download is not accepted.
    """
    state = progress(root, plan)
    specs = {str(obj.get("object_id", "")): obj for obj in plan.get("objects", [])}
    expanded = int(plan.get("expanded_max_bytes") or 0)
    items = []
    for target in state["targets"]:
        object_id = target["object_id"]
        spec = specs.get(object_id, {})
        path = Path(target["path"])
        item = {
            "object_id": object_id,
            "path": target["relative_path"],
            "absolute_path": target["path"],
            "dataset": target.get("dataset", ""),
            "expected_bytes": spec.get("expected_bytes"),
            "max_bytes": spec.get("max_bytes"),
            "expected_sha256": spec.get("expected_sha256"),
            "format": str(spec.get("format", "")),
            "errors": [],
        }
        part = _part(path, spec, plan)
        if part.is_file():
            item["part_bytes"] = part.stat().st_size
        if not path.is_file():
            item["errors"].append("目标文件不存在")
            item["ok"] = False
            items.append(item)
            continue
        size = path.stat().st_size
        item["actual_bytes"] = size
        if item["expected_bytes"] is not None and size != item["expected_bytes"]:
            item["errors"].append(f"字节数不符：期望 {item['expected_bytes']}，实际 {size}")
        if item["max_bytes"] is not None and size > item["max_bytes"]:
            item["errors"].append(f"超过字节上限 {item['max_bytes']}")
        if size == 0:
            item["errors"].append("目标文件为空")
        try:
            from ..acquisition import validate_asset
            item["sha256"] = validate_asset(path, spec, spec.get("expanded_max_bytes", expanded) or int(spec.get("max_bytes") or 0))
        except Exception as exc:  # noqa: BLE001 - fail closed with a readable reason
            item["sha256"] = _file_sha256(path)
            item["errors"].append(f"{type(exc).__name__}: {exc}")
        item["ok"] = not item["errors"]
        items.append(item)
    verified = [item for item in items if item["ok"]]
    return {
        "schema": "pipeline-download-verification-v1",
        "run_id": str(plan.get("run_id", "")),
        "ok": len(verified) == len(items) and bool(items) and not plan.get("blocked_count"),
        "blocked_count": plan.get("blocked_count", 0),
        "objects": len(items),
        "verified": len(verified),
        "failed": len(items) - len(verified),
        "expected_bytes": sum(item["expected_bytes"] or 0 for item in items),
        "actual_bytes": sum(item.get("actual_bytes", 0) for item in items),
        "items": items,
    }


def queue_failure(log_lines: list[str]) -> str:
    """run_public_acquisition.py can exit 0 with partial_ready; inspect its JSON report."""
    errors = []
    status = None
    # A transient failure followed by a successful retry is normal. Only the LAST
    # outcome per object is authoritative; earlier errors are progress history.
    last_by_object = {}
    for line in log_lines:
        try:
            payload = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("schema_version") == SCHEMA and "status" in payload:
            status = str(payload.get("status"))
        if "object" in payload:
            last_by_object[str(payload.get("object"))] = payload
    for object_id, payload in last_by_object.items():
        if payload.get("error"):
            errors.append(f"{object_id}: {payload.get('error')}")
    if errors:
        return " | ".join(errors[-3:])[:500]
    if status and status != "snapshot_complete":
        return f"采集队列未完整完成：{status}"
    return ""


class PipelineDownloadManager:
    """In-process job registry for loopback dashboard requests."""

    def __init__(self, root):
        self.root = _root(root)
        self._jobs: dict[str, dict] = {}
        self._lock = threading.RLock()
        self._directory = self.root / "data/interim/pipeline-download-ui/jobs"
        for path in self._directory.glob("_*.json"):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
                job["plan"] = json.loads((self.root / job["plan_path"]).read_text(encoding="utf-8"))
                if job["status"] in _ACTIVE:
                    job.update(status="interrupted", error="服务已重启，可按原选择重试。")
                self._jobs[job["id"]] = job
            except (OSError, ValueError, KeyError):
                continue

    def _save(self, job: dict) -> None:
        from ..data_pipeline.inventory import atomic_json
        saved = {key: job[key] for key in
                 ("id", "source_id", "object_id", "status", "created_at", "finished_at",
                  "returncode", "error", "plan_path")}
        atomic_json(self._directory / f"_{job['id']}.json", saved)

    def sources(self) -> dict:
        return catalog(self.root)

    def _active_job(self, source_id: str, object_id: str | None) -> dict | None:
        for job in self._jobs.values():
            if job["source_id"] == source_id and job.get("object_id", "") == (object_id or "") and job["status"] in _ACTIVE:
                return job
        return None

    def start(self, source_id: str, object_id: str | None = None) -> dict:
        plan_path, plan = build_plan(self.root, source_id, object_id)
        with self._lock:
            if source_id == FROZEN_SOURCE_ID:
                for active in self._jobs.values():
                    if active["source_id"] == source_id and active["status"] in _ACTIVE:
                        if active["object_id"] == (object_id or ""):
                            return self._public(active)
                        raise PipelineDownloadError("本机已有冻结库存恢复任务运行中。")
            active = self._active_job(source_id, object_id)
            if active is not None:
                return self._public(active)
            job_id = uuid.uuid4().hex[:12]
            job = {
                "id": job_id,
                "source_id": source_id,
                "object_id": object_id or "",
                "status": "starting",
                "created_at": _now(),
                "finished_at": "",
                "returncode": None,
                "error": "",
                "cancel_requested": False,
                "plan_path": str(plan_path.relative_to(self.root)),
                "plan": plan,
                "runner": "scripts/run_dashboard_recovery.py" if plan.get("frozen_recovery") else "scripts/run_public_acquisition.py",
                "log": deque(maxlen=40),
                "transferred_bytes": 0,
                "expected_bytes": 0,
                "percent": None,
                "speed_bps": 0.0,
                "_last_bytes": 0,
                "_last_ts": time.monotonic(),
            }
            self._jobs[job_id] = job
            self._save(job)
        script = self.root / job["runner"]
        if not script.is_file():
            with self._lock:
                job["status"] = "failed"
                job["error"] = "采集脚本不存在。"
                self._save(job)
            return self._public(job)
        env = os.environ.copy()
        src = str(self.root / "src")
        env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else src
        command = [sys_executable(), str(script), "--plan", str(plan_path), "--root", str(self.root)]
        if plan.get("frozen_recovery"):
            command.extend(["--job-id", job_id])
        job["command"] = " ".join([str(script.relative_to(self.root)), "--plan", job["plan_path"], "--root", str(self.root)])
        try:
            proc = subprocess.Popen(command, cwd=str(self.root), env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, bufsize=1)
        except OSError as exc:
            with self._lock:
                job["status"] = "failed"
                job["error"] = f"无法启动采集脚本：{type(exc).__name__}"
                self._save(job)
            return self._public(job)
        with self._lock:
            job["proc"] = proc
            if job["cancel_requested"]:
                proc.terminate()
            else:
                job["status"] = "running"
            self._save(job)
        threading.Thread(target=self._pump, args=(job_id,), daemon=True).start()
        threading.Thread(target=self._watch, args=(job_id,), daemon=True).start()
        return self._public(job)

    def _pump(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            proc = job.get("proc")
        if proc is None or proc.stdout is None:
            return
        for line in proc.stdout:
            with self._lock:
                job["log"].append(line.rstrip()[:300])

    def _refresh(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
        if job["plan"].get("frozen_recovery"):
            try:
                state = json.loads((frozen_job_path(self.root, job_id) / "_status.json").read_text())
            except (OSError, ValueError):
                return
            with self._lock:
                job.update(state)
            return
        try:
            state = progress(self.root, job["plan"])
        except (ValueError, OSError):
            # Files may move between stat calls while the worker atomically promotes a part.
            return
        queue_path = self.root / "data/interim" / job["plan"]["run_id"] / "_status.json"
        try:
            rows = {row["id"]: row for row in json.loads(queue_path.read_text())["objects"]}
        except (OSError, ValueError, KeyError):
            rows = {}
        for target in state["targets"]:
            row = rows.get(target["object_id"], {})
            if row:
                if target["state"] == "verified-or-cached" and row["state"] == "downloaded_verified" and target["size"] == row["bytes"]:
                    target["state"] = "verified"
                elif row["state"] != "downloaded_verified" and (row.get("error") or target["state"] != "downloading"):
                    target["state"] = row["state"]
                target["error"] = row.get("error")
                target["sha256"] = row.get("sha256")
        now = time.monotonic()
        with self._lock:
            delta = now - job.get("_last_ts", now)
            diff = max(0, state["transferred_bytes"] - job.get("_last_bytes", 0))
            if delta >= 0.5:
                job["speed_bps"] = diff / delta
                job["_last_ts"] = now
                job["_last_bytes"] = state["transferred_bytes"]
            job["transferred_bytes"] = state["transferred_bytes"]
            job["expected_bytes"] = state["expected_bytes"]
            job["bytes_is_exact"] = state["bytes_is_exact"]
            job["percent"] = state["percent"]
            job["targets"] = state["targets"]
            if job["status"] == "starting" and state["transferred_bytes"] > 0:
                job["status"] = "running"

    def _watch(self, job_id: str) -> None:
        while True:
            with self._lock:
                proc = self._jobs[job_id].get("proc")
            returncode = proc.poll() if proc is not None else 0
            self._refresh(job_id)
            if returncode is not None:
                break
            time.sleep(0.5)
        with self._lock:
            job = self._jobs[job_id]
            targets = job.get("targets", [])
            verified = job.get("target_verified", sum(t["state"] == "verified" for t in targets))
            target_count = job.get("target_count", len(targets))
            errors = [t["error"] for t in targets if t.get("error")]
            blocked = job["plan"].get("blocked_count", 0)
            status = "failed"
            error = " | ".join(errors[:3]) or queue_failure(list(job["log"]))
            if job["cancel_requested"]:
                status, error = "cancelled", "已取消；保留未完成下载，可从原任务重试。"
            elif returncode == 0 and target_count and verified == target_count and not blocked:
                status, error = "completed", ""
            elif verified:
                status = "partial"
            elif any(t["state"] == "blocked_access" for t in targets):
                status = "permission_denied"
            elif any("mismatch" in e.lower() or e in {"HTTP 404", "HTTP 410"} for e in errors):
                status = "version_unavailable"
            if blocked and status != "cancelled":
                error = f"基线另有 {blocked:,} 个文件缺少获准的恢复路径。 " + error
            job.update(status=status, error=error or ("" if status == "completed" else "采集未完成。"),
                       returncode=returncode, finished_at=_now(), speed_bps=0.0)
            self._save(job)

    def _public(self, job: dict) -> dict:
        result = {k: v for k, v in job.items() if not k.startswith("_") and k not in {"proc", "plan", "log"}}
        result["log"] = list(job.get("log", []))
        # The browser uses job_id; keep the legacy id for existing API clients.
        result["job_id"] = result.get("id", "")
        result["blocked_count"] = job.get("plan", {}).get("blocked_count", 0)
        return result

    def status(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise PipelineDownloadError("下载任务不存在。")
            # The worker samples live disk progress. After a restart, sample a
            # persisted job once so polling does not repeatedly stat every target.
            if "targets" in job:
                return self._public(job)
        self._refresh(job_id)
        with self._lock:
            return self._public(job)

    def jobs(self, target_limit: int | None = None) -> list[dict]:
        with self._lock:
            ids = list(self._jobs)
        result = [self.status(job_id) for job_id in ids]
        if target_limit is not None:
            for job in result:
                targets = job.get("targets", [])
                job.setdefault("target_count", len(targets))
                job.setdefault("target_verified", sum(target["state"] == "verified" for target in targets))
                job["targets"] = targets[:target_limit]
        return result

    def cancel(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise PipelineDownloadError("下载任务不存在或看板已重启。")
            if job["status"] in _TERMINAL:
                return self._public(job)
            job["cancel_requested"] = True
            job["status"] = "cancelling"
            self._save(job)
            proc = job.get("proc")
        if proc is not None and proc.poll() is None:
            proc.terminate()
        return self.status(job_id)

    def retry(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise PipelineDownloadError("下载任务不存在或看板已重启。")
            source_id, object_id = job["source_id"], job.get("object_id") or None
        old = self.status(job_id)
        if old["status"] in _ACTIVE:
            self.cancel(job_id)
            for _ in range(30):
                if self.status(job_id)["status"] in _TERMINAL:
                    break
                time.sleep(0.1)
            else:
                raise PipelineDownloadError("原任务仍在取消，请等待结束后重试。")
        return self.start(source_id, object_id)


def sys_executable() -> str:
    import sys
    return sys.executable
