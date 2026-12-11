"""Append raw-file entries without refreshing or replacing frozen snapshots."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path

from ..data_pipeline.contract import digest, file_hash
from ..data_pipeline.inventory import atomic_json, now

SCHEMA = "dashboard-raw-extensions-v1"
ADAPTERS = {"json_array", "jsonl", "mxode", "agris", "html", "file_asset"}


def raw_path(root: Path, rel: str) -> Path:
    if (not isinstance(rel, str) or not rel.startswith("data/raw/") or "\\" in rel or
            ".." in Path(rel).parts or Path(rel).as_posix() != rel):
        raise ValueError("expected a normalized data/raw path")
    path = root / rel
    if not path.resolve().is_relative_to((root / "data/raw").resolve()):
        raise ValueError("raw path escapes data/raw")
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("raw path must not traverse symlinks")
    return path


def freeze_entry(root: Path, spec: dict) -> dict:
    path = raw_path(root, spec["path"])
    if spec.get("adapter") not in ADAPTERS or not spec.get("dataset") or not spec.get("source_id"):
        raise ValueError("entry requires dataset, source_id and a supported adapter")
    count = spec.get("parsed_records")
    if count is not None and (type(count) is not int or count < 0):
        raise ValueError("parsed_records must be a nonnegative integer or null")
    before = path.stat()
    if not path.is_file():
        raise ValueError("raw input is not a regular file")
    sha = file_hash(path)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("raw file changed during registration")
    return {**spec, "role": "primary", "bytes": before.st_size, "mtime_ns": before.st_mtime_ns,
            "sha256": sha, "registered_at": now()}


@contextmanager
def _manifest_lock(root: Path, manifest: Path, *, wait: bool):
    manifest.parent.mkdir(parents=True, exist_ok=True)
    legacy = manifest.with_suffix(".lock")
    try:
        import fcntl
    except ImportError:
        # Retain exclusive-file locking for Windows registration callers.
        fd = os.open(legacy, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            yield
        finally:
            legacy.unlink()
        return
    lock = root / "data/interim/acquisition-target-locks/_dashboard-raw-extensions.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise FileExistsError(lock) from error
        # A previous program version may still hold its exclusive-file lock.
        if legacy.exists():
            raise FileExistsError(legacy)
        yield


def register_batch(root: Path, specs: list[dict], *, dry_run: bool = False,
                   preserve_existing: bool = False, wait: bool = False) -> dict:
    root = root.resolve()
    manifest = root / "data/manifests/dashboard-raw-extensions.json"
    with nullcontext() if dry_run else _manifest_lock(root, manifest, wait=wait):
        payload = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {"schema_version": SCHEMA, "files": []}
        if payload.get("schema_version") != SCHEMA:
            raise ValueError("unsupported raw extension manifest")
        existing = {e["path"]: e for e in payload["files"]}
        if len(existing) != len(payload["files"]):
            raise ValueError("existing raw manifest has duplicate paths")
        added, unchanged, skipped = [], [], []
        seen = set()
        for spec in specs:
            rel = spec["path"]
            if rel in seen:
                raise ValueError("batch contains duplicate paths")
            seen.add(rel)
            if preserve_existing and rel in existing:
                raw_path(root, rel)
                unchanged.append(rel)
                continue
            try:
                entry = freeze_entry(root, spec)
            except FileNotFoundError:
                skipped.append({"path": rel, "reason": "file_missing"})
                continue
            old = existing.get(rel)
            if old:
                for key in ("bytes", "mtime_ns", "dataset", "adapter", "source_id", "sha256"):
                    if key in old and entry.get(key) != old[key]:
                        raise ValueError("frozen entry differs; use a new raw path: " + rel)
                unchanged.append(rel)
            else:
                added.append(entry)
        if added and not dry_run:
            payload["files"].extend(added)
            payload["generated_at"] = now()
            atomic_json(manifest, payload)
        return {"dry_run": dry_run, "added": [e["path"] for e in added], "unchanged": unchanged,
                "skipped": skipped, "total_entries": len(existing) + len(added)}


def runtime_receipts(root: Path) -> Path:
    return root / "data/manifests/dashboard-raw-restorations"


def register_restoration(root: Path, spec: dict) -> dict:
    """Publish a fresh local fingerprint without changing the historical manifest."""
    entry = freeze_entry(root, spec)
    key = hashlib.sha256(entry["path"].encode()).hexdigest()
    directory = runtime_receipts(root) / key[:2]
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{key}-{entry['mtime_ns']}-{entry['sha256']}.json"
    if not path.exists():
        atomic_json(path, entry)
    return entry


def partial_owner(spec: dict) -> str:
    """The same approved target keeps its partial across selection sizes."""
    return digest({key: value for key, value in spec.items()
                   if key not in {"object_id", "dashboard_object_id", "allowed_hosts", "expanded_max_bytes"}})
