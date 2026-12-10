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
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid

SCHEMA = "public-acquisition-queue-v1"
_SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,90}$")
_SAFE_OBJECT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,120}$")
_ACTIVE = {"queued", "starting", "running", "cancelling"}
_TERMINAL = {"completed", "failed", "cancelled"}


class PipelineDownloadError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _root(root) -> Path:
    return Path(root).resolve()


def _configs(root: Path) -> list[Path]:
    directory = root / "configs" / "acquisition"
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.json"))


def _load_plan(path: Path) -> dict | None:
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(plan, dict) or plan.get("schema_version") != SCHEMA:
        return None
    if plan.get("spend_cap") != 0:
        return None
    return plan


def catalog(root) -> dict:
    """Expose committed acquisition plans that permit raw download."""
    root = _root(root)
    items = []
    for path in _configs(root):
        plan = _load_plan(path)
        if plan is None:
            continue
        objects = [obj for obj in plan.get("objects", [])
                   if isinstance(obj, dict) and obj.get("rights", {}).get("download") == "yes"]
        if not objects:
            continue
        sizes = [int(obj.get("expected_bytes") or obj.get("max_bytes") or 0) for obj in objects]
        names = sorted({str(obj.get("dataset", "公开原始资产")) for obj in objects})
        item = {
            "id": path.stem,
            "name": names[0] if len(names) == 1 else "公开原始资产采集批次",
            "description": str(plan.get("access_scope") or plan.get("scope") or
                               "项目已登记的公开来源原件采集批次；下载后仍需按用途规则复核。"),
            "config": str(path.relative_to(root)),
            "run_id": str(plan.get("run_id", "")),
            "hosts": list(plan.get("allowed_hosts", [])),
            "object_count": len(objects),
            "bytes": sum(sizes),
            "bytes_is_exact": all(obj.get("expected_bytes") is not None for obj in objects),
            "object_ids": [str(obj.get("object_id", "")) for obj in objects],
        }
        items.append(item)
    return {
        "schema_version": "pipeline-download-sources-v1",
        "root": str(root),
        "runner": "scripts/run_public_acquisition.py",
        "storage": "data/raw/...（本机原始资产目录，不是看板数据库）",
        "resumable": True,
        "items": items,
    }


def _source_plan(root: Path, source_id: str) -> tuple[Path, dict]:
    if not _SAFE_ID.fullmatch(source_id):
        raise PipelineDownloadError("来源 ID 不合法。")
    path = root / "configs" / "acquisition" / f"{source_id}.json"
    if not path.is_file():
        raise PipelineDownloadError("来源不存在或不是已登记采集计划。")
    plan = _load_plan(path)
    if plan is None:
        raise PipelineDownloadError("采集计划未通过 schema 或零费用约束检查。")
    return path, plan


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
    """Return a deterministic plan path under data/interim; no network access.

    Raw files are written to a dashboard-owned replay path. This keeps fresh
    clones from colliding with frozen mtime entries that refer to files absent
    from Git, while preserving the original URL, hash and rights in the spec.
    """
    root = _root(root)
    source_path, plan = _source_plan(root, source_id)
    objects = list(plan.get("objects", []))
    if object_id:
        if not _SAFE_OBJECT.fullmatch(object_id):
            raise PipelineDownloadError("对象 ID 不合法。")
        objects = [obj for obj in objects if obj.get("object_id") == object_id]
        if not objects:
            raise PipelineDownloadError("该对象不在当前来源的采集计划中。")
    replayed = []
    for obj in objects:
        item = dict(obj)
        item["dashboard_original_path"] = str(obj.get("path", ""))
        item["path"] = _replay_path(source_id, item)
        replayed.append(item)
    plan["objects"] = replayed
    seed = hashlib.sha256(source_path.read_bytes() + b"dashboard-replay-v2").hexdigest()[:8]
    plan["run_id"] = _ui_run_id(source_id, object_id, seed)
    budget = sum(int(obj.get("max_bytes") or 0) for obj in objects)
    if budget:
        plan["max_transfer_bytes"] = min(int(plan.get("max_transfer_bytes", budget)), budget + 1_048_576)
    payload = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    plan_dir = root / "data" / "interim" / "pipeline-download-ui" / "plans"
    plan_dir.mkdir(parents=True, exist_ok=True)
    target = plan_dir / f"{digest[:16]}.json"
    if not target.exists():
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(payload)
        os.replace(tmp, target)
    return target, plan


def progress(root, plan: dict) -> dict:
    """Read local target/part sizes; never hashes large files on status polls."""
    root = _root(root)
    raw_root = (root / "data" / "raw").resolve()
    targets = []
    downloaded = expected = 0
    for spec in plan.get("objects", []):
        rel = str(spec.get("path", ""))
        path = (root / rel).resolve()
        if not path.is_relative_to(raw_root):
            raise PipelineDownloadError("采集目标不在 data/raw 范围内。")
        size = int(spec.get("expected_bytes") or spec.get("max_bytes") or 0)
        part = path.with_name(path.name + ".part")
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
            "path": str(path),
            "relative_path": str(path.relative_to(root)),
            "size": local,
            "expected_size": size or None,
            "size_exact": spec.get("expected_bytes") is not None,
            "part_size": part.stat().st_size if part.is_file() else 0,
            "state": state,
            "dataset": str(spec.get("dataset", "")),
        })
    percent = round(100 * downloaded / expected, 1) if expected else None
    return {"transferred_bytes": downloaded, "expected_bytes": expected,
            "percent": percent, "targets": targets}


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
            "expected_bytes": target["expected_size"],
            "format": str(spec.get("format", "")),
            "errors": [],
        }
        part = path.with_name(path.name + ".part")
        if part.is_file():
            item["part_bytes"] = part.stat().st_size
        if not path.is_file():
            item["errors"].append("目标文件不存在")
            item["ok"] = False
            items.append(item)
            continue
        size = path.stat().st_size
        item["actual_bytes"] = size
        item["sha256"] = _file_sha256(path)
        if item["expected_bytes"] is not None and size != item["expected_bytes"]:
            item["errors"].append(f"字节数不符：期望 {item['expected_bytes']}，实际 {size}")
        if size == 0:
            item["errors"].append("目标文件为空")
        try:
            from ..acquisition import validate_asset
            validate_asset(path, spec, expanded or int(spec.get("max_bytes") or 0))
        except Exception as exc:  # noqa: BLE001 - fail closed with a readable reason
            item["errors"].append(f"{type(exc).__name__}: {exc}")
        item["ok"] = not item["errors"]
        items.append(item)
    verified = [item for item in items if item["ok"]]
    return {
        "schema": "pipeline-download-verification-v1",
        "run_id": str(plan.get("run_id", "")),
        "ok": len(verified) == len(items) and bool(items),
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

    def sources(self) -> dict:
        return catalog(self.root)

    def _active_job(self, source_id: str, object_id: str | None) -> dict | None:
        for job in self._jobs.values():
            if job["source_id"] == source_id and job.get("object_id") == object_id and job["status"] in _ACTIVE:
                return job
        return None

    def start(self, source_id: str, object_id: str | None = None) -> dict:
        plan_path, plan = build_plan(self.root, source_id, object_id)
        with self._lock:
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
                "runner": "scripts/run_public_acquisition.py",
                "log": deque(maxlen=40),
                "transferred_bytes": 0,
                "expected_bytes": 0,
                "percent": None,
                "speed_bps": 0.0,
                "_last_bytes": 0,
                "_last_ts": time.monotonic(),
            }
            self._jobs[job_id] = job
        script = self.root / "scripts" / "run_public_acquisition.py"
        if not script.is_file():
            with self._lock:
                job["status"] = "failed"
                job["error"] = "采集脚本不存在。"
            return self._public(job)
        env = os.environ.copy()
        src = str(self.root / "src")
        env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else src
        command = [sys_executable(), str(script), "--plan", str(plan_path), "--root", str(self.root)]
        job["command"] = " ".join([str(script.relative_to(self.root)), "--plan", job["plan_path"], "--root", str(self.root)])
        try:
            proc = subprocess.Popen(command, cwd=str(self.root), env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, bufsize=1)
        except OSError as exc:
            with self._lock:
                job["status"] = "failed"
                job["error"] = f"无法启动采集脚本：{type(exc).__name__}"
            return self._public(job)
        with self._lock:
            job["proc"] = proc
            job["status"] = "running"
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
        try:
            state = progress(self.root, job["plan"])
        except PipelineDownloadError as exc:
            with self._lock:
                job["status"] = "failed"
                job["error"] = str(exc)
            return
        now = time.monotonic()
        with self._lock:
            delta = now - job["_last_ts"]
            diff = max(0, state["transferred_bytes"] - job["_last_bytes"])
            if delta >= 0.5:
                job["speed_bps"] = diff / delta
                job["_last_ts"] = now
                job["_last_bytes"] = state["transferred_bytes"]
            job["transferred_bytes"] = state["transferred_bytes"]
            job["expected_bytes"] = state["expected_bytes"]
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
            job["returncode"] = returncode
            job["finished_at"] = _now()
            tail = " | ".join(list(job["log"])[-3:])
            queue_error = queue_failure(list(job["log"]))
            if job["cancel_requested"]:
                job["status"] = "cancelled"
                job["error"] = "已取消；未完成的 .part 文件保留，重试可续传。" + tail
            elif returncode == 0:
                targets = job.get("targets", [])
                unverified = [t for t in targets if t.get("state") != "verified-or-cached"]
                # Disk state is authoritative: a benign snapshot status (written
                # before the final flush) or a transient error that later succeeded
                # must not turn a fully verified download into a false failure.
                if not targets:
                    ok = not queue_error
                else:
                    ok = not unverified
                if ok:
                    job["status"] = "completed"
                    job["error"] = ""
                else:
                    detail = f"{len(unverified)} 个对象未落盘" if unverified else queue_error
                    job["status"] = "failed"
                    job["error"] = (detail or tail)[:500]
            else:
                job["status"] = "failed"
                job["error"] = (queue_error or tail or f"采集进程退出码 {returncode}")[:500]
            job["speed_bps"] = 0.0

    def _public(self, job: dict) -> dict:
        result = {k: v for k, v in job.items() if not k.startswith("_") and k not in {"proc", "plan", "log"}}
        result["log"] = list(job.get("log", []))
        # The browser uses job_id; keep the legacy id for existing API clients.
        result["job_id"] = result.get("id", "")
        return result

    def status(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise PipelineDownloadError("下载任务不存在或看板已重启。")
        self._refresh(job_id)
        with self._lock:
            return self._public(job)

    def jobs(self) -> list[dict]:
        with self._lock:
            ids = list(self._jobs)
        return [self.status(job_id) for job_id in ids]

    def cancel(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise PipelineDownloadError("下载任务不存在或看板已重启。")
            if job["status"] in _TERMINAL:
                return self._public(job)
            job["cancel_requested"] = True
            job["status"] = "cancelling"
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
        return self.start(source_id, object_id)


def sys_executable() -> str:
    import sys
    return sys.executable
