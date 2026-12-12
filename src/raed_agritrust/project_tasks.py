"""Local archive inspection and persistent cleaning progress."""
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
import time
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from .acquisition import lease
from .archives import zip_members
from .dashboard.raw_display import source_family
from .data_pipeline.inventory import atomic_json, now
from .project_knowledge import _assets, build, source_policy


WORK = Path("data/interim/project-knowledge")
MODES = {"audit", "build", "documents"}


def _read(root, name, fallback):
    try:
        return json.loads((root / WORK / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return fallback


def archives(root):
    return _read(root, "_archives.json", {"items": [], "counts": {}})


def audit(root, progress=lambda event: None):
    raw = root / "data/raw"
    approved = {asset["path"] for asset in _assets(root, source_policy(root))}
    paths = sorted(path for path in raw.rglob("*") if path.suffix.lower() == ".zip"
                   and not path.is_symlink() and path.is_file())
    items = []
    for offset, path in enumerate(paths, 1):
        rel = path.relative_to(root).as_posix()
        item = {"path": rel, "name": path.name, "family": source_family(path.relative_to(raw)),
                "status": "configured" if rel in approved else "pending_review"}
        try:
            with ZipFile(path) as archive:
                members = [member for member in zip_members(archive, 32 << 30) if not member.is_dir()]
            item.update(bytes=path.stat().st_size, expanded_bytes=sum(member.file_size for member in members),
                        kinds=dict(Counter(Path(member.filename).suffix.lower() or "无扩展名" for member in members)),
                        members=len(members))
        except (BadZipFile, OSError, ValueError):
            item["status"] = "inspection_failed"
        items.append(item)
        progress({"phase": "inspecting", "completed": offset, "total": len(paths), "asset": path.name})
    report = {"inspected_at": now(), "items": items, "counts": dict(Counter(item["status"] for item in items))}
    with lease(root / WORK / "_archive-report.lock", wait=True):
        atomic_json(root / WORK / "_archives.json", report)
    return report


def status(root):
    result = _read(root, "_task.json", {"state": "idle"})
    if result["state"] not in {"queued", "running"}:
        return result
    if result["state"] == "queued" and time.time() - result["enqueued"] < 20:
        return result
    with (root / WORK / "_task-worker.lock").open("a") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return result
    current = _read(root, "_task.json", result)
    if current.get("run_id") == result.get("run_id") and current["state"] in {"queued", "running"}:
        return {**current, "state": "interrupted", "message": "任务进程已停止，可以重新运行。"}
    return current


def start(root, mode):
    if mode not in MODES:
        raise ValueError("清洗任务类型无效。")
    with lease(root / WORK / "_task-submit.lock"):
        if status(root)["state"] in {"queued", "running"}:
            raise ValueError("已有数据清洗任务正在运行。")
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6]
        state = {"state": "queued", "mode": mode, "run_id": run_id, "enqueued": time.time()}
        atomic_json(root / WORK / "_task.json", state)
        command = [sys.executable, str(root / "scripts/prepare_project_knowledge.py"), "--root", str(root), "dashboard-task", run_id]
        try:
            with (root / WORK / f"_task-{run_id}.log").open("w", encoding="utf-8") as log:
                worker = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                          start_new_session=True)
                Thread(target=worker.wait, daemon=True).start()
        except OSError:
            atomic_json(root / WORK / "_task.json", {**state, "state": "failed", "message": "无法启动清洗进程。"})
            raise
        return state


def run(root, run_id):
    target = root / WORK / "_task.json"
    with lease(root / WORK / "_task-worker.lock"):
        base = _read(root, "_task.json", {})
        if base.get("run_id") != run_id or base.get("state") != "queued":
            raise ValueError("任务已失效。")
        latest, last = {}, 0.0

        def progress(event):
            nonlocal last
            changed = (event.get("phase"), event.get("asset")) != (latest.get("phase"), latest.get("asset"))
            if changed:
                for key in ("asset", "member", "rows", "bytes", "total_bytes"):
                    latest.pop(key, None)
            latest.update(event)
            if changed or time.monotonic() - last >= 0.5:
                atomic_json(target, {**base, "state": "running", **latest})
                last = time.monotonic()

        progress({"phase": "starting"})
        try:
            if base["mode"] == "audit":
                report = audit(root, progress)
                result = {"archives": len(report["items"]), "counts": report["counts"]}
            elif base["mode"] == "build":
                report = build(root, "zip-" + run_id, progress=progress)
                result = {k: report[k] for k in ("statistical_observations", "reference_cards", "skipped_inputs", "run_id")}
            else:
                from .project_documents import prepare_documents

                report = prepare_documents(root, "pmc-" + run_id, progress=progress)
                result = {**report["counts"], "index_status": report["status"]}
        except Exception:
            atomic_json(target, {**base, **latest, "state": "failed",
                        "message": "处理失败。请检查本机任务日志和数据登记后重试。"})
            raise
        atomic_json(target, {**base, **latest, "state": "done", "result": result})
