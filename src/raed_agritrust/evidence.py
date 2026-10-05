"""Archive reviewed, visible collaboration records with content-addressed snapshots.

This module does not intercept chats or redact arbitrary personal information.
Callers must review files before invoking record_session.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def _within(root: Path, relative: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute():
        raise ValueError("Evidence paths must be relative to the repository")
    resolved = (root / candidate).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("Evidence path escapes the repository")
    return resolved


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _reviewable_bytes(path: Path) -> bytes:
    if path.stat().st_size > 2_000_000:
        raise ValueError("Use an external artifact manifest for files over 2 MB")
    content = path.read_bytes()
    text = content.decode("utf-8-sig")
    suspicious = (
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        r"\b(?:ghp_|github_pat_|sk-proj-)[A-Za-z0-9_\-]{16,}",
        r"\bAKIA[A-Z0-9]{16}\b",
    )
    if any(re.search(pattern, text) for pattern in suspicious):
        raise ValueError("Possible credential found; review and redact the input")
    return content


def record_session(root: Path, session_id: str, files: list[str]) -> Path:
    """Freeze reviewed UTF-8 files; never overwrite an existing session."""
    root = root.resolve()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,100}", session_id):
        raise ValueError("Session ID must be 3-101 lowercase letters, digits or hyphens")
    if not files:
        raise ValueError("At least one reviewed file is required")
    destination = _within(root, f"docs/ai-sessions/{session_id}/manifest.json")
    if destination.exists():
        raise FileExistsError("Session already archived; create a new session ID")
    # Check all inputs before creating any archive files.
    prepared = [(name, _reviewable_bytes(_within(root, name))) for name in files]
    entries = []
    for name, content in prepared:
        digest = _digest(content)
        archive_name = f"docs/ai-sessions/objects/{digest}.txt"
        archived = _within(root, archive_name)
        archived.parent.mkdir(parents=True, exist_ok=True)
        try:
            with archived.open("xb") as handle:
                handle.write(content)
        except FileExistsError:
            if _digest(archived.read_bytes()) != digest:
                raise ValueError("Existing evidence object is corrupt")
        entries.append({"original_path": Path(name).as_posix(), "archive_path": archive_name,
                        "sha256": digest, "bytes": len(content)})
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                            capture_output=True, text=True, check=False)
    manifest = {
        "schema_version": "1.0",
        "session_id": session_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_head_before_archive": result.stdout.strip() if result.returncode == 0 else None,
        "capture_scope": "explicitly supplied reviewed visible records; not automatic full chat capture",
        "artifacts": entries,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return destination


def verify_manifest(root: Path, manifest_path: str) -> int:
    root = root.resolve()
    manifest = json.loads(_within(root, manifest_path).read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "1.0" or not manifest.get("artifacts"):
        raise ValueError("Unsupported or empty session manifest")
    for item in manifest["artifacts"]:
        content = _within(root, item["archive_path"]).read_bytes()
        if _digest(content) != item["sha256"] or len(content) != item["bytes"]:
            raise ValueError(f"Evidence integrity check failed: {item['archive_path']}")
    return len(manifest["artifacts"])
