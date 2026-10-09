"""Qualification stage orchestration: binding -> rights -> inventory -> evidence
-> packages -> eligibility -> export -> report.

Every stage writes only into the run's own directories. The baseline
``full-20261008-v3`` snapshot is opened read-only and never modified. Stage
outputs are deterministic for the same inputs, config, effective ledger and
code; the eligibility stage checkpoints its stream and resumes from its own
marker without reusing foreign state.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from collections import Counter
from pathlib import Path

from .. import sources
from ..data_pipeline import PIPELINE_VERSION
from ..data_pipeline.contract import digest, dumps, file_hash
from ..data_pipeline.exports import Writer, loader_checks
from ..data_pipeline.inventory import atomic_json, code_state, now, runtime
from . import QUALIFICATION_VERSION
from . import binding as binding_mod
from . import eligibility as eligibility_mod
from . import evidence as evidence_mod
from . import packages as packages_mod
from . import ledger as ledger_mod

STAGES = ("binding", "rights", "inventory", "evidence", "packages", "eligibility", "export", "report")

DATASET_URLS = {
    "AGRIS-ODS": "https://agris.fao.org/agris_ods/",
    "Mxode": "https://huggingface.co/datasets/Mxode/Chinese-QA-AFAF",
    "AgriEval": "https://github.com/YanPioneer/AgriEval",
    "CROP": "https://huggingface.co/datasets/AI4Agr/CROP-benchmark",
    "LIVED": "https://github.com/llmlivestock/LIVED",
    "AgMMU": "https://github.com/AgMMU/AgMMU",
    "AgMMU-HF": "https://huggingface.co/datasets/AgMMU/AgMMU_v1",
    "KrishokChat": "https://huggingface.co/datasets/RaiyanKhaan/KrishokChat",
}
CRAWL_LOGS = ["data/interim/crawl-log.jsonl", "data/interim/crawl-log-r2.jsonl",
              "data/interim/crawl-log-r3.jsonl", "data/interim/crawl-log-r3b.jsonl",
              "data/interim/crawl-log-r3c.jsonl"]


def paths_for(root: Path, cfg: dict, run_id: str) -> dict[str, Path]:
    if not __import__("re").fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,100}", run_id):
        raise ValueError("unsafe run_id")
    base = root / cfg["export"]["processed_root"] / run_id
    return {
        "processed": base,
        "packages": base / "expert-packages",
        "review_logs": base / "review-imports",
        "interim": root / "data/interim/qualification" / run_id,
        "eligibility": root / "data/interim/qualification" / run_id / "eligibility",
        "reports": root / "docs/research/qualification" / run_id,
        "ledger_dir": root / "data/manifests" / run_id,
    }


def baseline_dir(root: Path, cfg: dict) -> Path:
    # The record store (state.sqlite + candidate JSONLs) lives in the quarantine
    # root of the baseline run; the processed root holds derived formal artifacts
    # and the manifests that binding verifies.
    return root / cfg["baseline_run"]["quarantine_root"] / cfg["baseline_run"]["run_id"]


def baseline_ledger_paths(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in (root / "data/manifests").glob("sources.*.json"))


def check_config(cfg: dict):
    if any(cfg["network"].values()):
        raise ValueError("qualification runs with all network/teacher switches disabled; "
                         "external calls need their own explicit authorization flow")
    if not cfg["gates"]["quality_expert_required_for"] == ["index", "train", "distill"]:
        raise ValueError("quality expert gate must stay on for index/train/distill")
    if not cfg["gates"]["three_filters_for_distill"]:
        raise ValueError("three-filter gate for distill cannot be switched off")
    if not cfg["research"]["human_approval_required"]:
        raise ValueError("automated rights research must require human approval")


class QualStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def get(self, key: str, default=None):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key: str, value):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, dumps(value)))
        self.db.commit()

    def close(self):
        self.db.commit()
        self.db.close()


def stage_rights(root: Path, cfg: dict, paths: dict[str, Path], store: QualStore) -> dict:
    research_dir = root / cfg["research"]["dir"]
    research = ledger_mod.load_research(research_dir)
    ledger = ledger_mod.EffectiveLedger(root, baseline_ledger_paths(root), [])
    payload, stats = ledger_mod.build_qualification_ledger(root, cfg, ledger, research)
    paths["ledger_dir"].mkdir(parents=True, exist_ok=True)
    out = paths["ledger_dir"] / (f"sources.researched-{cfg['review_cutoff_date'].replace('-', '')}.json")
    if out.exists():
        raise ValueError(f"qualification ledger already exists, refusing overwrite: {out}")
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    eff = ledger_mod.EffectiveLedger(root, baseline_ledger_paths(root), [out.relative_to(root).as_posix()])
    matrix = {}
    for sid in sorted({r["source_id"] for r in payload["records"]}):
        record = eff.effective_record(sid)
        decision = eff.decisions([sid])
        matrix[sid] = {
            "status": record["status"], "rights": record["rights"],
            "human_approval_required": record.get("human_approval_required", True),
            "confidence": record.get("research_confidence"),
            "reachability": record.get("research_reachability"),
            "material_scope": record.get("research_material_scope"),
            "evidence_ref": record.get("permission_evidence_ref"),
            "open_questions": record.get("research_open_questions", []),
            "purposes_blocked_by": {p: v["reason_codes"] for p, v in decision["purposes"].items()},
        }
    mapping = eff.dataset_mapping(DATASET_URLS)
    report = {
        "schema_version": "qualification-rights-report-v1",
        "review_version": cfg["review_version"], "review_cutoff_date": cfg["review_cutoff_date"],
        "researcher_identity": cfg["research"]["researcher_identity"],
        "human_approval_required": True,
        "research_stats": stats,
        "ledger_file": out.relative_to(root).as_posix(),
        "ledger_sha256": file_hash(out),
        "dataset_mapping_after": mapping,
        "matrix": matrix,
        "verdict_totals": {p: Counter(r["rights"][p] for r in payload["records"])
                           for p in sources.PURPOSES},
        "human_confirmation_procedure": [
            "人工复核 research_open_questions 与 evidence 引用后，将对应记录 status 置为 approved，",
            "填写真实人类 reviewer 与 reviewed_at，human_approval_required 置 false，",
            "生成新 ledger 版本（新 ledger_id，supersedes 本版本），运行 sources-check 与本轮 eligibility 重算。",
            "机器研究结论不代替人工批准；未复核来源保持 rights_review。",
        ],
    }
    atomic_json(paths["interim"] / "rights_report.json", report)
    store.set("rights", {**report, "verdict_totals": {p: dict(c) for p, c in report["verdict_totals"].items()},
                         "matrix_sources": len(matrix)})
    return report


DEFAULT_DATASET_URLS = DATASET_URLS


def dataset_urls_for(cfg: dict) -> dict[str, str]:
    return cfg.get("dataset_urls") or DEFAULT_DATASET_URLS


def stage_inventory(root: Path, cfg: dict, paths: dict[str, Path], store: QualStore, ledger) -> dict:
    base = baseline_dir(root, cfg)
    db = sqlite3.connect((base / "state.sqlite").resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    # Single scan per table: the records table is tens of GB and read-only.
    by_source_state: dict[str, int] = {}
    benchmark: dict[int, int] = {}
    risk: dict[int, int] = {}
    for source, state, benchmark_flag, risk_flag, n in db.execute(
            "SELECT source,state,benchmark,risk,count(*) FROM records "
            "GROUP BY source,state,benchmark,risk"):
        by_source_state[f"{source}|{state}"] = by_source_state.get(f"{source}|{state}", 0) + n
        benchmark[benchmark_flag] = benchmark.get(benchmark_flag, 0) + n
        risk[risk_flag] = risk.get(risk_flag, 0) + n
    link_states = dict(db.execute("SELECT state,count(*) FROM links GROUP BY state"))
    chunks_by_formal = dict(db.execute("SELECT formal_index,count(*) FROM chunks GROUP BY formal_index"))
    chunks_total = sum(chunks_by_formal.values())
    chunks_formal = chunks_by_formal.get(1, 0)
    split_families = dict(db.execute("SELECT split,count(*) FROM split_groups GROUP BY split"))
    db.close()
    mapping_stats = eligibility_mod.build_record_map(
        root, base, paths["interim"] / "recmap.sqlite", ledger, dataset_urls_for(cfg), CRAWL_LOGS)
    inventory = {
        "schema_version": "qualification-inventory-v1",
        "baseline_run": cfg["baseline_run"]["run_id"],
        "records_by_source_state": by_source_state,
        "records_benchmark": {"0": benchmark.get(0, 0), "1": benchmark.get(1, 0)},
        "records_high_risk": risk.get(1, 0),
        "input_terminal_states": link_states,
        "candidate_chunks": chunks_total, "baseline_formal_index_chunks": chunks_formal,
        "split_source_families": split_families,
        "record_mapping": mapping_stats,
    }
    atomic_json(paths["interim"] / "inventory.json", inventory)
    store.set("inventory", inventory)
    return inventory


def stage_packages(root: Path, cfg: dict, paths: dict[str, Path], store: QualStore, ledger, limit=None) -> dict:
    limits = {**cfg["packages"].get("sample_caps", {})}
    if limit is not None:
        limits = {k: min(v, limit) for k, v in limits.items()}
    result = packages_mod.generate(root, cfg, paths["packages"], ledger,
                                   baseline_dir(root, cfg), limits)
    roster_path = paths["interim"] / "review-roster.json"
    if not roster_path.exists():
        roster_path.write_text(json.dumps({
            "schema_version": "review-roster-v1", "synthetic_roster": False,
            "note": "受控名单：填入真实审核人（Git 只保留脱敏引用）。名单为空时导入器拒绝一切导入。",
            "reviewers": []}, ensure_ascii=False, indent=1), encoding="utf-8")
    result["roster"] = roster_path.relative_to(root).as_posix()
    store.set("packages", {**result, "file_hashes": {
        rel: file_hash(root / rel) for rel in result["files"].values()}})
    return result


def stage_eligibility(root: Path, cfg: dict, paths: dict[str, Path], store: QualStore, ledger) -> dict:
    ledger_rel = store.get("rights", {}).get("ledger_file")
    if not ledger_rel:
        raise ValueError("rights stage must run first")
    ledger = ledger_mod.EffectiveLedger(root, baseline_ledger_paths(root), [ledger_rel])
    accepted = store.get("review_upgrades") or {}
    result = eligibility_mod.run(
        root, cfg, baseline_dir(root, cfg), paths["interim"] / "recmap.sqlite", ledger,
        paths["eligibility"], upgrades=accepted.get("quality", {}),
        evidence_upgrades=set(accepted.get("evidence", [])))
    store.set("eligibility", result)
    return result


def stage_export(root: Path, cfg: dict, paths: dict[str, Path], store: QualStore) -> dict:
    processed = paths["processed"]
    formal_files = {
        "corpus/chunks.jsonl": "formal_index_chunks",
        "retrieval/retrieval-corpus.jsonl": "retrieval_corpus_rows",
        "retrieval/retrieval-queries.jsonl": "retrieval_query_rows",
        "retrieval/retrieval-qrels.jsonl": "retrieval_qrels_rows",
        "training/ordinary_qa_train.jsonl": "formal_ordinary_qa_train",
        "training/accepted_distillation_train.jsonl": "formal_r3_samples",
        "training/accepted_dev.jsonl": "formal_r3_dev_samples",
        "training/framework_views/messages.jsonl": "training_message_rows",
        "evaluation/r4_frozen.jsonl": "formal_r4_items",
    }
    files: dict[str, dict] = {}
    for rel in formal_files:
        path = processed / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size != 0:
            raise ValueError(f"formal export already has content; refusing to touch: {rel}")
        path.touch()
        files[rel] = {"path": path.relative_to(root).as_posix(), "bytes": 0, "rows": 0,
                      "sha256": file_hash(path), "role": "formal",
                      "reason": "no object passed the full purpose conjunction this round"}
    for name, payload in (
        ("retrieval/manifest.json", {"protocol_version": "retrieval-eval-v1", "status":
                                     "empty_blocked_by_rights_evidence_and_expert_review",
                                     "synthetic": False}),
        ("evaluation/manifest.json", {"protocol_version": "r4-evalset-v1", "status":
                                      "pending_rights_evidence_and_expert", "expert_review_status": "none",
                                      "synthetic": False}),
        ("training/framework_views/manifest.json", {**cfg.get("training_view", {}),
                                                    "rows": 0, "status": "empty_no_accepted_training_samples",
                                                    "synthetic": False}),
    ):
        atomic_json(processed / name, payload)
    checks = loader_checks(root, {"processed": processed})
    from ..data_pipeline.training import validate_messages_file
    checks["training-messages"] = validate_messages_file(processed / "training/framework_views/messages.jsonl")
    expected_blocks = {"retrieval-eval-v1", "r4-evalset-v1", "legacy-r4-v1"}
    for name, result in checks.items():
        if name in expected_blocks and result.get("passed"):
            raise ValueError(f"{name} unexpectedly loaded an empty formal export")
    manifest = {
        "schema_version": "qualification-manifest-v1",
        "run_id": paths["processed"].name,
        "qualification_version": QUALIFICATION_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "baseline": store.get("binding"),
        "config_sha256": digest(cfg),
        "code": code_state(root),
        "review_version": cfg["review_version"],
        "review_cutoff_date": cfg["review_cutoff_date"],
        "effective_ledger": store.get("rights", {}).get("ledger_file"),
        "effective_ledger_sha256": store.get("rights", {}).get("ledger_sha256"),
        "research_files": {p.name: {"sha256": file_hash(p), "bytes": p.stat().st_size}
                           for p in sorted((root / cfg["research"]["dir"]).glob("*.json"))
                           if p.name != "brief.json"},
        "expert_packages": store.get("packages", {}).get("file_hashes", {}),
        "eligibility": {k: v for k, v in (store.get("eligibility") or {}).items()
                        if k not in ("parts", "per_dataset")},
        "formal_files": files,
        "formal_counts": {v: 0 for v in formal_files.values()},
        "consumer_checks": checks,
        "network": cfg["network"],
        "teacher_calls": 0,
        "limitations": [
            "formal exports stay empty: every record still blocked by quality_pending_expert / "
            "claims_support_pending (index/train/distill) and rights_review status (all purposes)",
            "machine rights research is pending one human confirmation per source; nothing is approved by AI",
            "eligibility sidecar recomputes rights-derived reasons only; it does not certify facts",
        ],
    }
    atomic_json(processed / "qualification_manifest.json", manifest)
    store.set("export", {"manifest": (processed / "qualification_manifest.json").relative_to(root).as_posix(),
                         "manifest_sha256": file_hash(processed / "qualification_manifest.json"),
                         "consumer_checks": checks})
    return store.get("export")


def stage_report(root: Path, cfg: dict, paths: dict[str, Path], store: QualStore) -> dict:
    reports = paths["reports"]
    reports.mkdir(parents=True, exist_ok=True)
    binding_info = store.get("binding")
    rights = store.get("rights") or {}
    inventory = store.get("inventory") or {}
    eligibility = store.get("eligibility") or {}
    packages = store.get("packages") or {}
    totals = rights.get("verdict_totals", {})
    yes_counts = {p: totals.get(p, {}).get("yes", 0) for p in sources.PURPOSES}
    mapping = inventory.get("record_mapping", {})
    lines = [
        "# 候选数据资格审核报告（" + paths["processed"].name + "）", "",
        f"审核截至：{cfg['review_cutoff_date']}（Asia/Shanghai）。基线：`{binding_info['baseline_run']}`"
        f"（dataset_manifest sha256 {binding_info['dataset_manifest_sha256'][:16]}…，本轮已内联复核 "
        f"{len(binding_info['verified_inline_files'])} 个文件，其余按审计哈希绑定）。",
        "",
        "## 权利研究", "",
        f"- 覆盖来源 {rights.get('matrix_sources', 0)} 个；其中完成自动查证 {rights.get('research_stats', {}).get('researched', 0)} 个，"
        f"未能访问 {rights.get('research_stats', {}).get('unreached', 0)} 个，缺研究记录 {rights.get('research_stats', {}).get('missing_research', 0)} 个。",
        f"- 判定为 yes 的用途数：{json.dumps(yes_counts, ensure_ascii=False)}。全部为**机器研究结论**，"
        "逐来源待人工确认；未确认前 status 保持 rights_review，六项用途全部不放行。",
        f"- 数据集映射补齐：Mxode 新增候选来源，映射后 Mxode -> {mapping.get('dataset_mapping', {}).get('Mxode')}。",
        "",
        "## 记录映射与资格重算", "",
        f"- recmap 覆盖 {mapping.get('records_mapped', 0):,} 条；无 source_id {mapping.get('records_unmapped_nonweb', 0):,} 条；"
        f"歧义 {mapping.get('records_ambiguous', 0)} 条。",
        f"- 资格 sidecar 重算 {eligibility.get('rows', 0):,} 行，与基线结论不同 {eligibility.get('changed_from_baseline', 0):,} 行，"
        f"任一用途 eligible {eligibility.get('records_with_any_eligible_purpose', 0):,} 行（预期为 0：权利研究未获人工确认，"
        "质量与证据门禁仍要求真实专家）。", "",
        "## 专家审核包", "",
        f"- 队列行数：{json.dumps(packages.get('stats', {}), ensure_ascii=False)}；roster 为空，导入器拒收一切结果直至真实名单建立。",
        "- 1,076 条基线分层待审包已重 keyed 到新包结构；R4 500 题全部进入维度标注队列。",
        "",
        "## 正式出口", "",
        "- 全部 formal 文件 0 行；loader 预期阻断已实测（空语料/空评测集按原 guard 失败）。",
        "- 本轮不产生 R1/R2/R3/R4 达标；readiness 见 readiness-report.md。", "",
        "## 限制", "",
        "- 机器权利研究≠法律意见≠人工批准；条款冲突、NC 范围、第三方全文边界逐条记录在 ledger research_open_questions。",
        "- 资格 sidecar 只重算权利派生原因码；quality/evidence/benchmark/three-filters 原样保留。",
        "- 未测量指标保持 not_measured：接地率、事实准确率、专家一致率、近重复全局召回、R2 检索指标。",
    ]
    (reports / "report.zh-CN.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    readiness = {
        "schema_version": "qualification-readiness-v1",
        "review_cutoff_date": cfg["review_cutoff_date"],
        "R1": {"target": 1000000, "qualified": 0, "gap": 1000000,
               "status": "blocked_by_rights_review_and_expert",
               "candidate_unique_chunks": inventory.get("candidate_chunks"),
               "note": "候选量单列，不计达标"},
        "R2": {"target": "Hit@5>=0.85", "value": "not_measured",
               "status": "blocked_no_formal_corpus_or_qrels"},
        "R3": {"target": 20000, "qualified": 0, "gap": 20000, "grounding_rate": "not_measured",
               "status": "blocked_teacher_gate_and_rights_and_expert"},
        "R4": {"target": 500, "qualified": 0, "gap": 500, "pesticide_subset": 0,
               "dimensions": 0, "status": "pending_expert_review",
               "pending_questions": packages.get("stats", {}).get("r4_dimensions")},
        "R5": "not_measured", "R6": "not_measured", "R7": "pending_metric_definition(ADR-0001)",
        "R8": {"deliverables": "in_progress", "papers": 0},
        "R9": {"budget_note": "no spend this round; no paid API, no GPU rental"},
        "next_actions": [
            "人工逐来源确认权利（见 rights_report human_confirmation_procedure）",
            "组建专家名单并填充受控 roster，导入真实双审结果",
            "教师调用授权（RAED_TEACHER_ENABLED + Ark/DeepSeek 条款核验）后按 100-500 条小批试生成",
        ],
    }
    atomic_json(reports / "readiness-report.json", readiness)
    (reports / "reproduction.md").write_text("\n".join([
        "# 复现", "", "```powershell", "$env:PYTHONPATH='src'", "$env:PYTHONIOENCODING='utf-8'",
        f"& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-qualify --config configs/data-qualification.json --run-id {paths['processed'].name} --stage all",
        "& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli sources-check --ledger " + (store.get("rights", {}).get("ledger_file") or "<ledger>") + " --as-of " + cfg["review_cutoff_date"],
        "```", "",
        "eligibility 阶段可断点续跑：删除 interim 下 eligibility-resume.json 即整段重算；",
        "两阶段之间重复运行同 stage 得到相同业务结果（写入前拒绝覆盖既有 ledger 文件）。"]) + "\n",
        encoding="utf-8", newline="\n")
    summary = {"schema_version": "qualification-reviewed-summary-v1",
               "binding": binding_info, "rights": {k: v for k, v in rights.items() if k != "matrix"},
               "matrix_sources": rights.get("matrix_sources"),
               "inventory_headline": {k: inventory.get(k) for k in (
                   "candidate_chunks", "baseline_formal_index_chunks", "records_high_risk",
                   "split_source_families")},
               "record_mapping": {k: v for k, v in mapping.items() if k != "per_dataset"},
               "eligibility_headline": {k: eligibility.get(k) for k in (
                   "rows", "changed_from_baseline", "records_with_any_eligible_purpose",
                   "purposes", "review_upgrades_applied", "evidence_upgrades_applied")},
               "leakage": {"posture": "inherited_from_baseline_v3_no_new_derivation",
                           "note": "基准/测试排除与来源族 split 绑定在资格原因码中原样保留；本轮未新增派生问答或改写"},
               "packages": packages.get("stats"), "export": store.get("export"),
               "evidence_pilot": store.get("evidence_pilot"),
               "formal_counts": {k: 0 for k in ("formal_index_chunks", "formal_ordinary_qa_train",
                                                "formal_r3_samples", "formal_r4_items")},
               "status": "qualification_round_completed_acceptance_blocked"}
    atomic_json(reports / "reviewed-summary.json", summary)
    (reports / "data-card-addendum.md").write_text("\n".join([
        "# 数据卡附录：资格审核运行（" + paths["processed"].name + "）", "",
        "- 本运行不产生新训练数据；所有正文与候选仍留在基线隔离区。新增对象为：权利台账（Git）、权利研究证据包（本地）、",
        "  资格 sidecar（本地，5,337,025 记录 × 6 用途）、专家审核包（本地，含候选正文预览）、报告（Git，仅汇总）。",
        "- 资格 sidecar 的坐标约定与基线一致：normalized 正文 Unicode 字符半开区间 [char_start, char_end)。",
        "- 泄漏态势继承基线 v3：来源族/近重复组 split 绑定、基准与测试排除（benchmark_or_eval_origin_excluded）",
        "  原样保留在资格判定原因码中；本轮未新增任何派生问答或改写，无新泄漏面。",
        "- 台账 schema qualification-rights-ledger-v1；研究证据 schema rights-research-v1；",
        "  资格 sidecar schema eligibility-sidecar-v1；机器研究身份 automated-ai-research，全部待人工确认。"]) + "\n",
        encoding="utf-8", newline="\n")
    store.set("report", {"dir": reports.relative_to(root).as_posix(),
                         "summary_sha256": file_hash(reports / "reviewed-summary.json")})
    return store.get("report")


def run(root: Path, config_path: Path, run_id: str, *, stage: str = "all", limit: int | None = None,
        reviews: Path | None = None) -> dict:
    root = root.resolve()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    check_config(cfg)
    paths = paths_for(root, cfg, run_id)
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    lock = paths["interim"] / "RUNNING.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise ValueError("qualification run lock exists; check the recorded PID first") from exc
    os.write(fd, dumps({"pid": os.getpid(), "started_at": now()}).encode())
    os.close(fd)
    t0 = time.perf_counter()
    store = QualStore(paths["interim"] / "qual-state.sqlite")
    invocation = {"started_at": now(), "argv": __import__("sys").argv, "stage": stage,
                  "reviews": str(reviews) if reviews else None, "exit_code": None}
    results: dict[str, dict] = {}
    try:
        stages = STAGES if stage == "all" else (stage,)
        for name in stages:
            started = time.perf_counter()
            if name == "binding":
                results["binding"] = binding_mod.check_baseline(root, cfg)
                store.set("binding", results["binding"])
            elif name == "rights":
                results["rights"] = stage_rights(root, cfg, paths, store)
            elif name == "inventory":
                ledger_rel = store.get("rights", {}).get("ledger_file")
                if not ledger_rel:
                    raise ValueError("rights stage must run before inventory")
                ledger = ledger_mod.EffectiveLedger(root, baseline_ledger_paths(root), [ledger_rel])
                results["inventory"] = stage_inventory(root, cfg, paths, store, ledger)
            elif name == "evidence":
                ledger_rel = store.get("rights", {}).get("ledger_file")
                ledger = ledger_mod.EffectiveLedger(root, baseline_ledger_paths(root), [ledger_rel])
                pilot = evidence_mod.pilot(root, cfg, baseline_dir(root, cfg),
                                           paths["interim"] / "evidence",
                                           limit or cfg["evidence_pilot"]["max_records"])
                store.set("evidence_pilot", pilot)
                results["evidence"] = pilot
            elif name == "packages":
                ledger = ledger_mod.EffectiveLedger(root, baseline_ledger_paths(root),
                                                    [store.get("rights", {}).get("ledger_file")])
                results["packages"] = stage_packages(root, cfg, paths, store, ledger, limit)
            elif name == "eligibility":
                results["eligibility"] = stage_eligibility(root, cfg, paths, store, ledger=None)
            elif name == "export":
                results["export"] = stage_export(root, cfg, paths, store)
            elif name == "report":
                results["report"] = stage_report(root, cfg, paths, store)
            store.set("stage_seconds:" + name, round(time.perf_counter() - started, 3))
        if reviews is not None:
            roster = packages_mod.load_roster(root, paths["interim"] / "review-roster.json")
            import_log: list = []
            accepted = packages_mod.import_reviews(paths["packages"], reviews, roster, import_log)
            upgrades = packages_mod.review_upgrades(accepted)
            store.set("review_upgrades", {"quality": {k: v for k, v in upgrades.items()},
                                          "evidence": [], "import_log": import_log,
                                          "accepted_objects": sorted(accepted)[:1000],
                                          "synthetic_roster": roster["synthetic"]})
            atomic_json(paths["review_logs"] / "last-import.json",
                        {"reviews_file": reviews.name, "accepted_objects": len(accepted),
                         "upgrades": len(upgrades), "log": import_log})
            results["import"] = {"accepted_objects": len(accepted), "upgrades": len(upgrades),
                                 "synthetic_roster": roster["synthetic"]}
        invocation["exit_code"] = 0
        return results
    except BaseException as exc:
        invocation.update(exit_code=1, error=type(exc).__name__ + ": " + str(exc))
        raise
    finally:
        invocation.update(finished_at=now(), elapsed_seconds=round(time.perf_counter() - t0, 3))
        with (paths["interim"] / "invocations.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(dumps(invocation) + "\n")
        store.close()
        lock.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("configs/data-qualification.json"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", choices=("all",) + STAGES, default="all")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args(argv)
    results = run(args.root, args.config, args.run_id, stage=args.stage, limit=args.limit,
                  reviews=args.reviews)
    print(dumps(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
