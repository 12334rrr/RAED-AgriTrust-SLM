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
                overview["stages_headline"] = load_json(summary_path).get("stages_headline")
            except (OSError, ValueError):
                pass
        return overview

    # ------------------------------------------------------------------
    # rich release views: files / preview / sources / requirements /
    # quarantine. Bounded reads only; preview paths whitelisted through
    # the release manifest.
    # ------------------------------------------------------------------

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_RE.fullmatch(run_id or ""):
            raise DashboardError("invalid run id")
        base = self.root / "data/processed/auto-release" / run_id
        if not (base / "release_manifest.json").exists():
            raise DashboardError(f"unknown auto-release run: {run_id}")
        return base

    def files(self, run_id: str) -> dict:
        base = self._run_dir(run_id)
        manifest = load_json(base / "release_manifest.json")
        files = manifest.get("files") or {}
        groups: dict[str, list] = {}
        for rel, entry in sorted(files.items()):
            top = rel.split("/", 1)[0]
            groups.setdefault(top, []).append({
                "path": rel, "rows": entry.get("rows"), "bytes": entry.get("bytes"),
                "sha256": (entry.get("sha256") or "")[:16],
                "role": entry.get("role"),
            })
        return {"run_id": run_id, "groups": groups, "total_files": len(files),
                "overall_status": manifest.get("overall_status")}

    def preview(self, run_id: str, rel: str, cursor: int = 0, limit: int = 10,
                filters: list[tuple[str, str]] | None = None, q: str = "",
                skip: int = 0) -> dict:
        """Byte-cursor paginated preview of one release JSONL file.

        The path must be listed in the release manifest (whitelist); rows are
        clipped; the scan is bounded by bytes and wall clock. ``filters`` are
        exact-match (dotted-path allowed) predicates evaluated per row;
        ``q`` is a case-insensitive substring over the serialized row;
        ``skip`` jumps that many matching rows (for filtered pagination).
        """
        from .data import MAX_RECORD_BYTES, clip_tree
        import time as _time
        base = self._run_dir(run_id)
        manifest = load_json(base / "release_manifest.json")
        entry = (manifest.get("files") or {}).get(rel)
        if entry is None or not rel.endswith(".jsonl"):
            raise DashboardError("文件不在发布清单中或不可预览")
        path = base / rel
        total_bytes = int(entry.get("bytes") or 0)
        if cursor < 0 or cursor >= max(total_bytes, 1):
            raise DashboardError("游标越界")
        limit = max(1, min(int(limit), 20))
        filters = [(f, v) for f, v in (filters or []) if f]
        q = (q or "").strip()
        skip = max(0, int(skip or 0))
        rows: list = []
        scanned = 0
        scanned_rows = 0
        skipped_matches = 0
        next_cursor = None
        exhausted = False
        deadline = _time.monotonic() + 30.0

        def field_value(row: dict, dotted: str):
            node = row
            for part in dotted.split("."):
                if not isinstance(node, dict) or part not in node:
                    return None
                node = node[part]
            return node

        with path.open("rb") as fh:
            fh.seek(cursor)
            while scanned < 192 * 1024 * 1024:
                if _time.monotonic() > deadline:
                    break
                line = fh.readline(MAX_RECORD_BYTES + 1)
                if not line:
                    exhausted = True
                    break
                if len(line) > MAX_RECORD_BYTES:
                    break
                if len(line) > MAX_RECORD_BYTES:
                    break
                scanned += len(line)
                scanned_rows += 1
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    if not filters and not q:
                        rows.append({"preview_error": "invalid_json_line"})
                    continue
                if filters and not all(
                        str(field_value(row, f)) == v for f, v in filters):
                    continue
                if q:
                    try:
                        haystack = json.dumps(row, ensure_ascii=False, default=str)
                    except (TypeError, ValueError):
                        haystack = str(row)
                    if q.lower() not in haystack.lower():
                        continue
                if skipped_matches < skip:
                    skipped_matches += 1
                    continue
                rows.append(clip_tree(row, 4000))
                if len(rows) >= limit:
                    break
            else:
                exhausted = True
        if not exhausted and len(rows) >= limit:
            next_cursor = cursor + scanned
        return {"file": rel, "cursor": cursor, "next_cursor": next_cursor,
                "next_skip": 0, "returned": len(rows), "scanned_rows": scanned_rows,
                "scanned_bytes": scanned,
                "exhausted": exhausted, "file_rows": entry.get("rows"),
                "file_bytes": entry.get("bytes"),
                "filter": {"fields": dict(filters), "q": q, "skip": skip},
                "sha256": (entry.get("sha256") or "")[:16], "rows": rows}

    def sources(self, run_id: str) -> dict:
        """Per-source rights + license + obligations + Chinese notes (138 rows)."""
        base = self._run_dir(run_id)
        prov = base / "provenance" / "source_and_license_refs.jsonl"
        if not prov.exists():
            raise DashboardError("provenance view missing")
        notes_path = base / "provenance" / "source_notes_zh.json"
        notes = {}
        if notes_path.exists():
            try:
                notes = (load_json(notes_path).get("sources") or {})
            except (OSError, ValueError):
                notes = {}
        rows = []
        counts: dict[str, int] = {}
        with prov.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                row = json.loads(line)
                status = row.get("status") or "unknown"
                counts[status] = counts.get(status, 0) + 1
                note = notes.get(row.get("source_id") or "", {})
                rows.append({
                    "source_id": row.get("source_id"),
                    "status": status,
                    "license_family": row.get("license_family"),
                    "rights": row.get("rights") or {},
                    "obligations": row.get("obligations") or {},
                    "evidence_ref": row.get("permission_evidence_ref"),
                    "human_review_performed": row.get("human_review_performed"),
                    "name_zh": note.get("name_zh"),
                    "note_zh": note.get("note_zh"),
                    "license_zh": note.get("license_zh"),
                })
        return {"run_id": run_id, "total": len(rows), "status_counts": counts,
                "sources": rows}

    def requirements(self, run_id: str) -> dict:
        """R1-R9 requirement panels, assembled only from real counts."""
        base = self._run_dir(run_id)
        ready = load_json(base / "READY.json") if (base / "READY.json").exists() else {}
        manifest = load_json(base / "release_manifest.json")
        summary_path = (self.root / "docs/research/auto-release" / run_id /
                        "release-summary.json")
        summary = load_json(summary_path) if summary_path.exists() else {}
        r4_path = base / "evaluation" / "r4_manifest.json"
        r4 = load_json(r4_path) if r4_path.exists() else {}
        stages = manifest.get("stages") or {}
        counts = ready.get("counts") or {}
        elig = stages.get("eligibility") or {}
        corpus = stages.get("corpus") or {}
        audit = stages.get("audit") or {}
        meta_path = base / "training" / "teacher_pilot_meta.json"
        pilot = load_json(meta_path) if meta_path.exists() else {}
        pilot_stats = pilot.get("stats") or {}
        files = manifest.get("files") or {}
        pilot_rows = (files.get("training/teacher_pilot.jsonl") or {}).get("rows", 0)
        retrieval = {}
        for source in (stages.get("eval") or {}, summary):
            report = (source.get("retrieval_auto_report") or {}) if isinstance(source, dict) else {}
            if report:
                retrieval = report
                break
        rdv2_path = (self.root / "docs/research/auto-release" / run_id /
                     "readiness-report-v2.json")
        rdv2 = load_json(rdv2_path) if rdv2_path.exists() else {}
        if not rdv2:
            readiness_path = summary_path.with_name("readiness-report.json")
            rdv2 = load_json(readiness_path) if readiness_path.exists() else {}

        def verdict(key, fallback):
            item = rdv2.get(key) or {}
            return item.get("verdict", item.get("status", fallback)) if isinstance(item, dict) else item

        def disclosures(key, fallback):
            item = rdv2.get(key) or {}
            return "；".join(item.get("disclosures", []) or [item.get("note") or fallback])

        formal_r3 = counts.get("teacher_distillation", 0)
        panels = [
            {"id": "R1", "title": "知识片段 ≥100万",
             "status": verdict("R1", "未核验，不作达标判定"),
             "metrics": [
                 {"k": "发布知识语料", "v": counts.get("knowledge_corpus", 0)},
                 {"k": "资格放行记录(index)", "v": (elig.get("eligible_per_purpose") or {}).get("index", 0)},
                 {"k": "span抽样复验(0失败)", "v": corpus.get("span_samples_reverified", 0)},
             ],
             "gap": disclosures("R1", "权利为机器查证；近重复全局召回未测")},
            {"id": "R2", "title": "Hit@5 ≥85%",
             "status": verdict("R2", "自动口径测量，非验收结果"),
             "metrics": [
                 {"k": "查询池(自动构造)", "v": retrieval.get("queries_total", 0)},
                 {"k": "Hit@5(自动口径)", "v": retrieval.get("hit@5")},
                 {"k": "nDCG@5(自动口径)", "v": retrieval.get("ndcg@5")},
                 {"k": "中位延迟(秒)", "v": retrieval.get("median_latency_seconds")},
             ],
             "gap": "缺专家相关性金标；自动池为自引用构造"},
            {"id": "R3", "title": "接地蒸馏 ≥2万 & 接地率≥90%",
             "status": verdict("R3", f"正式R3={formal_r3}；试点{pilot_rows}条"),
             "metrics": [
                 {"k": "正式R3样本", "v": formal_r3},
                 {"k": "试点采纳", "v": pilot_rows},
                 {"k": "三关通过率", "v": pilot.get("three_filter_pass_rate")},
                 {"k": "请求/成功", "v": f"{pilot_stats.get('requests', 0)} / {pilot_stats.get('request_ok', 0)}"},
             ],
             "gap": "教师生成须单独授权；接地率与v1专家支持层尚待校准"},
            {"id": "R4", "title": "评测集 ≥500 / ≥4维 / 农药≥100",
             "status": verdict("R4", "自动评测不代表v1验收"),
             "metrics": [
                 {"k": "总题数", "v": (r4.get("counts") or {}).get("total", counts.get("automatic_evaluation", 0))},
                 {"k": "农药子集", "v": (r4.get("counts") or {}).get("pesticide_subset")},
                 {"k": "可答题", "v": (r4.get("counts") or {}).get("answerable")},
                 {"k": "维度覆盖", "v": json.dumps((r4.get("counts") or {}).get("by_dimension", {}), ensure_ascii=False)},
             ],
             "gap": disclosures("R4", "维度标签为规则标注；expert_review_status=none")},
            {"id": "R5", "title": "学生模型 ≤14B / 单卡48G", "status": "not_measured",
             "metrics": [], "gap": "无训练与推理记录"},
            {"id": "R6", "title": "准确率提升 ≥5pp", "status": "not_measured",
             "metrics": [], "gap": "无同底座训练前后对比"},
            {"id": "R7", "title": "幻觉检出率降低 ≥30%", "status": "pending(ADR-0001)",
             "metrics": [], "gap": "指标语义待课题负责人确认"},
            {"id": "R8", "title": "报告/模型/评测集/论文", "status": "进行中",
             "metrics": [
                 {"k": "数据与评测集", "v": "已交付（本发布）"},
                 {"k": "算法模型", "v": "未完成"},
                 {"k": "论文", "v": 0},
             ], "gap": ""},
            {"id": "R9", "title": "周期2年 / 经费4万",
             "status": "教师试点有请求，费用未核" if pilot_stats.get("requests", 0) else "本运行教师请求为0",
             "metrics": [
                 {"k": "教师试点请求", "v": pilot_stats.get("requests", 0)},
                 {"k": "试点采纳", "v": pilot_rows},
             ], "gap": "供应商计费口径未核"},
        ]
        return {
            "run_id": run_id,
            "overall": ready.get("status"),
            "role_counts": counts,
            "audit": {"passed": audit.get("passed"), "findings": audit.get("findings")},
            "panels": panels,
            "remap": stages.get("remap") or {},
            "corpus_funnel": {
                "input_chunks": corpus.get("input_rows"),
                "accepted": corpus.get("accepted"),
                "blocked_index": corpus.get("blocked_index"),
            },
            "lineage": {
                "baseline": manifest.get("baseline"),
                "git_sha": (manifest.get("code") or {}).get("git_sha"),
                "config_sha256": (manifest.get("config_sha256") or "")[:16],
                "v2_ledger": manifest.get("v2_ledger"),
                "limitations": manifest.get("limitations"),
            },
        }

    def quarantine(self, run_id: str) -> dict:
        path = (self.root / "data/quarantine/auto-release" / run_id /
                "quarantine-ledger.json")
        if not path.exists():
            raise DashboardError("quarantine ledger missing")
        payload = load_json(path)
        payload["_path"] = path.relative_to(self.root).as_posix()
        return payload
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
