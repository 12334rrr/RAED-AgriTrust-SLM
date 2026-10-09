"""Read-only qualification view: rights matrix, eligibility headline, packages.

Loads only small audited JSONs (manifests, reports). It never decompresses
record payloads and never serves bulk data; large sidecars stay referenced by
path and hash. This view is clearly labelled as the qualification snapshot,
distinct from the completed normalization snapshot.
"""
from __future__ import annotations

import json
from pathlib import Path

from .data import DashboardError, RUN_RE, load_json

MAX_MATRIX_SOURCES = 400


class QualificationView:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def runs(self) -> dict:
        out = []
        base = self.root / "data/processed/qualification"
        if base.is_dir():
            for path in sorted(base.glob("*/qualification_manifest.json")):
                manifest = load_json(path)
                out.append({"run_id": manifest.get("run_id") or path.parent.name,
                            "review_cutoff_date": manifest.get("review_cutoff_date"),
                            "review_version": manifest.get("review_version"),
                            "manifest_sha256": manifest.get("manifest_sha256"),
                            "status": "qualification_review_view",
                            "path": path.relative_to(self.root).as_posix()})
        return {"runs": out, "note": "资格审核视图与“格式清洗完成快照”相互独立，数字来自各自清单。"}

    def overview(self, run_id: str) -> dict:
        if not RUN_RE.fullmatch(run_id or ""):
            raise DashboardError("运行 ID 不合法。")
        processed = self.root / "data/processed/qualification" / run_id
        manifest_path = processed / "qualification_manifest.json"
        if not manifest_path.is_file():
            raise DashboardError("没有这个资格审核运行。")
        manifest = load_json(manifest_path)
        rights = {}
        rights_path = self.root / "data/interim/qualification" / run_id / "rights_report.json"
        if rights_path.is_file():
            full = load_json(rights_path)
            matrix = full.get("matrix", {})
            if len(matrix) > MAX_MATRIX_SOURCES:
                raise DashboardError("来源矩阵超过展示上限。")
            rights = {"review_cutoff_date": full.get("review_cutoff_date"),
                      "review_version": full.get("review_version"),
                      "researcher_identity": full.get("researcher_identity"),
                      "human_approval_required": full.get("human_approval_required"),
                      "research_stats": full.get("research_stats"),
                      "verdict_totals": full.get("verdict_totals"),
                      "dataset_mapping_after": full.get("dataset_mapping_after"),
                      "human_confirmation_procedure": full.get("human_confirmation_procedure"),
                      "matrix": matrix}
        readiness = {}
        readiness_path = self.root / "docs/research/qualification" / run_id / "readiness-report.json"
        if readiness_path.is_file():
            readiness = load_json(readiness_path)
        return {"run_id": run_id, "manifest": manifest, "rights": rights,
                "readiness": readiness,
                "scope": "qualification_review_view_not_acceptance",
                "notice": "机器权利研究结论待人工逐来源确认；正式 R1/R2/R3/R4 数量见 readiness，未测量项保持 not_measured。"}
