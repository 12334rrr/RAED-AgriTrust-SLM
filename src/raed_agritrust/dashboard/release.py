"""Read-only dashboard view over auto-release runs.

Mirrors ``dashboard.qualification``: only small audited JSONs
(``release_manifest.json`` / ``READY.json`` / ``readiness-report.json`` /
``release-summary.json``) are read; never large JSONL bodies. Adds the
auto-release run list and per-run overview so the observatory can show the
v2 automatic release alongside the v1 qualification view. Machine-produced
rows are always labeled ``human_review_performed=false`` — the page must not
present them as expert-reviewed.
"""
from __future__ import annotations

import json
from pathlib import Path

from .data import RUN_RE, DashboardError, load_json

MAX_FILES_LISTED = 80


class ReleaseView:
    def __init__(self, root: Path):
        self.root = root

    def runs(self) -> dict:
        base = self.root / "data/processed/auto-release"
        out = []
        if base.exists():
            for manifest_path in sorted(base.glob("*/release_manifest.json")):
                run_id = manifest_path.parent.name
                try:
                    payload = load_json(manifest_path)
                except (OSError, ValueError):
                    continue
                out.append({
                    "run_id": run_id,
                    "release_version": payload.get("release_version"),
                    "overall_status": payload.get("overall_status"),
                    "generated_at": payload.get("generated_at"),
                    "path": manifest_path.relative_to(self.root).as_posix(),
                })
        return {"runs": out, "scope": "auto_release_view_not_acceptance"}

    def overview(self, run_id: str) -> dict:
        if not RUN_RE.fullmatch(run_id or ""):
            raise DashboardError("invalid run id")
        base = self.root / "data/processed/auto-release" / run_id
        manifest_path = base / "release_manifest.json"
        if not manifest_path.exists():
            raise DashboardError(f"unknown auto-release run: {run_id}")
        manifest = load_json(manifest_path)
        files = manifest.get("files") or {}
        files_view = {rel: {"rows": f.get("rows"), "bytes": f.get("bytes"),
                            "sha256": (f.get("sha256") or "")[:12]}
                      for rel, f in sorted(files.items())[:MAX_FILES_LISTED]}
        rights = manifest.get("rights_v2") or {}
        overview = {
            "run_id": run_id,
            "manifest": {
                "release_version": manifest.get("release_version"),
                "qualification_version": manifest.get("qualification_version"),
                "overall_status": manifest.get("overall_status"),
                "role_status": manifest.get("role_status"),
                "baseline": manifest.get("baseline"),
                "v2_ledger": manifest.get("v2_ledger"),
                "generated_at": manifest.get("generated_at"),
                "limitations": manifest.get("limitations"),
            },
            "files": files_view,
            "files_total": len(files),
            "rights": {
                "status_counts": rights.get("status_counts"),
                "verdict_totals": rights.get("verdict_totals"),
                "audited_sources": (rights.get("stats") or {}).get("audited"),
                "human_review_performed": False,
            },
            "notice": ("自动发布视图：数据由机器协议 auto-agri-release-v2 产生，"
                       "human_review_performed=false；不冒称专家验证，不构成课题验收"),
        }
        for rel, key in (("READY.json", "ready"), ("CALIBRATION.json", "ready")):
            ready_path = base / rel
            if ready_path.exists():
                try:
                    overview[key] = load_json(ready_path)
                except (OSError, ValueError):
                    pass
                break
        readiness_path = self.root / "docs/research/auto-release" / run_id / "readiness-report.json"
        if readiness_path.exists():
            try:
                overview["readiness"] = load_json(readiness_path)
            except (OSError, ValueError):
                pass
        summary_path = self.root / "docs/research/auto-release" / run_id / "release-summary.json"
        if summary_path.exists():
            try:
                summary = load_json(summary_path)
                overview["stages_headline"] = {
                    "remap": summary.get("remap"),
                    "eligibility": {k: v for k, v in (summary.get("eligibility") or {}).items()
                                    if k in ("rows", "eligible_per_purpose",
                                             "records_with_any_eligible_purpose")},
                    "corpus": {k: v for k, v in (summary.get("corpus") or {}).items()
                               if k in ("accepted", "blocked_index", "blocked_chunk_quality",
                                        "span_samples_reverified")},
                    "qa": summary.get("qa"),
                    "audit": summary.get("audit"),
                }
            except (OSError, ValueError):
                pass
        return overview
