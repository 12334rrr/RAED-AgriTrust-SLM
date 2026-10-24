"""Auto-release stage orchestration (v2, no new human review).

Stage order: ``bind -> rights -> remap -> eligibility -> corpus -> qa -> eval
-> index -> export -> audit -> report``. Every stage writes only into the
run's own directories; the baseline snapshot ``full-20261008-v3`` stays
read-only. Heavy stages checkpoint by streamed line count and resume from
their marker without reusing foreign state. Failure of one object never
stops the run: the object is quarantined with a reason and the stream
continues.

The teacher branch is gated exactly like v1: when ``RAED_TEACHER_ENABLED``
is not truthy the distillation route records ``skipped`` and the run still
completes its local deliverables. No switch is modified to manufacture
authorization.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

from .. import sources
from ..data_pipeline import PIPELINE_VERSION
from ..data_pipeline.contract import digest, dumps, file_hash, question_key
from ..data_pipeline.inventory import atomic_json, code_state, now, runtime
from ..data_pipeline.pipeline import check_resources
from ..qualification import binding as binding_mod
from . import (
    AUTO_QUALIFICATION_VERSION, AUTO_RELEASE_VERSION, RUN_CONFIG_SCHEMA,
)
from . import ledger_v2 as ledger_mod

STAGES = ("bind", "rights", "remap", "eligibility", "corpus", "qa", "metadata",
          "index", "eval", "audit", "export", "report")

RUN_DATE_DEFAULT = "2026-10-10"
VALID_MONTHS = 6


def check_config(cfg: dict):
    if cfg.get("schema_version") != RUN_CONFIG_SCHEMA:
        raise ValueError("config schema_version must be " + RUN_CONFIG_SCHEMA)
    if not cfg.get("execution_mode") == "autonomous":
        raise ValueError("execution_mode must be autonomous for the v2 entry")
    if cfg.get("require_new_human_review"):
        raise ValueError("v2 autonomous run must not require new human review")
    if not cfg.get("empty_required_role_is_success") is False:
        raise ValueError("empty required roles can never count as success")
    if cfg.get("public_upload"):
        raise ValueError("public_upload must stay false")
    if any(cfg["network"].values()):
        raise ValueError("auto-release runs with all network switches disabled; "
                         "teacher/external calls need their own authorization flow")
    if not cfg["policy"]["unknown_rights_stay_quarantine"]:
        raise ValueError("unknown rights must stay quarantine")
    if not cfg["policy"]["keep_original_snapshots_read_only"]:
        raise ValueError("baseline snapshots are read-only under this protocol")


def paths_for(root: Path, cfg: dict, run_id: str) -> dict[str, Path]:
    if not __import__("re").fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,100}", run_id):
        raise ValueError("unsafe run_id")
    base = root / "data/processed/auto-release" / run_id
    return {
        "processed": base,
        "interim": root / "data/interim/auto-release" / run_id,
        "quarantine": root / "data/quarantine/auto-release" / run_id,
        "reports": root / "docs/research/auto-release" / run_id,
        "manifest_dir": root / "data/manifests" / run_id,
    }


def baseline_dir(root: Path, cfg: dict) -> Path:
    return root / cfg["baseline_run"]["quarantine_root"] / cfg["baseline_run"]["run_id"]


def baseline_ledger_paths(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix()
                  for p in (root / "data/manifests").glob("sources.*.json")
                  if (root / "data/manifests" / p.name).is_file())


def parse_env_gate(root: Path, gate_name: str) -> bool:
    """Read the teacher gate without printing or persisting any value."""
    value = os.environ.get(gate_name)
    if value is None:
        env_path = root / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                if key.strip() == gate_name:
                    value = val.strip()
                    break
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class RunStore:
    """Small checkpoint/state store for one run (same shape as v1 QualStore)."""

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


# ---------------------------------------------------------------------------
# stage: bind
# ---------------------------------------------------------------------------

def _runtime_light() -> dict:
    """Runtime info without the pyarrow probe (keeps the base CLI's
    zero-third-party-import property; pyarrow presence is recorded as
    not-probed here and is visible in the baseline manifests instead)."""
    import platform
    return {"python": sys.version, "executable": sys.executable,
            "sqlite": sqlite3.sqlite_version, "platform": platform.platform(),
            "pyarrow": "not_probed_by_auto_release_bind"}


def stage_bind(root: Path, cfg: dict, paths: dict[str, Path], store: RunStore) -> dict:
    binding = binding_mod.check_baseline(root, cfg)
    binding["prior_qualification_run"] = cfg.get("prior_qualification_run")
    binding["code_state"] = code_state(root)
    binding["runtime"] = _runtime_light()
    binding["config_sha256"] = digest(cfg)
    binding["teacher_gate"] = {
        "env_gate": cfg["teacher_route"]["env_gate"],
        "open": parse_env_gate(root, cfg["teacher_route"]["env_gate"]),
        "note": "gate state recorded as found; never modified by the run",
    }
    atomic_json(paths["interim"] / "binding.json", binding)
    store.set("binding", binding)
    return binding


# ---------------------------------------------------------------------------
# stage: rights
# ---------------------------------------------------------------------------

def stage_rights(root: Path, cfg: dict, paths: dict[str, Path], store: RunStore,
                 run_id: str, reviewed_at: str) -> dict:
    research_rel = cfg["rights"]["researched_ledger"]
    research_payload = json.loads((root / research_rel).read_text(encoding="utf-8"))
    research_sha = file_hash(root / research_rel)
    audit_dir = root / cfg["rights"]["audit_dir"] if cfg["rights"].get("audit_dir") \
        else paths["interim"] / "rights-audit"
    findings: dict[str, tuple[dict, str, str]] = {}
    for path in sorted(audit_dir.glob("*.v2.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != "auto-agri-rights-audit-v2":
            raise ValueError(f"unsupported audit schema in {path.name}")
        rel = path.relative_to(root).as_posix()
        sha = file_hash(path)
        for finding in payload.get("sources", []):
            sid = finding.get("source_id")
            if not sid:
                continue
            if sid in findings:
                raise ValueError(f"duplicate audit finding for {sid}")
            findings[sid] = (finding, rel, sha)
    valid_until = _shift_months(reviewed_at, VALID_MONTHS)
    supersede_ref = f"{research_rel}#{research_payload.get('ledger_id')}"
    records: list[dict] = []
    stats = Counter()
    per_family: Counter = Counter()
    for researched in research_payload["records"]:
        sid = researched["source_id"]
        hit = findings.get(sid)
        if hit is None:
            # No audit produced: keep the researched v1 record semantics under
            # the v2 ledger (all purposes stay blocked; quarantine downstream).
            record = {
                "source_id": sid,
                "status": researched.get("status", "rights_review"),
                "rights": {p: researched.get("rights", {}).get(p, "unknown")
                           for p in sources.PURPOSES},
                "publisher": researched.get("publisher"), "title": researched.get("title"),
                "canonical_url": researched.get("canonical_url"),
                "retrieved_at": researched.get("retrieved_at"),
                "document_type": researched.get("document_type"),
                "authority_level": researched.get("authority_level"),
                "region": researched.get("region"),
                "contains_personal_data": bool(researched.get("contains_personal_data", False)),
                "retention_rule": researched.get("retention_rule"),
                "permission_evidence_ref": researched.get("permission_evidence_ref"),
                "reviewer": researched.get("reviewer"),
                "reviewed_at": researched.get("reviewed_at"),
                "review_due_at": None, "rejection_reason": None,
                "supersedes": [], "human_approval_required": False,
                "new_candidate": False,
                "protocol_version": AUTO_QUALIFICATION_VERSION,
                "review_mode": "audit_missing_stays_research",
                "review_basis": "unresolved",
                "human_review_performed": False,
                "notes": "v2 audit absent; purposes stay blocked (fail closed)",
            }
            stats["no_audit"] += 1
        else:
            finding, audit_rel, audit_sha = hit
            record = ledger_mod.build_v2_record(
                researched, finding, run_id=run_id,
                auto_identity=cfg["rights"]["auto_identity"],
                reviewed_at=reviewed_at, valid_until=valid_until,
                audit_rel=audit_rel, audit_sha256=audit_sha,
                research_rel=research_rel, research_sha256=research_sha,
                supersede_ref=supersede_ref)
            stats["audited"] += 1
        records.append(record)
        per_family[record["status"]] += 1
    out = paths["manifest_dir"] / f"sources.auto-verified-{run_id}.json"
    written = ledger_mod.write_v2_ledger(root, out, records, run_id=run_id,
                                         reviewed_at=reviewed_at)
    verdict_totals = {p: dict(Counter(r["rights"][p] for r in records))
                      for p in sources.PURPOSES}
    result = {
        "schema_version": "auto-agri-rights-stage-v2",
        "v2_ledger": written,
        "researched_ledger": {"path": research_rel, "sha256": research_sha,
                              "records": len(research_payload["records"])},
        "audit_files": sorted(p.name for p in audit_dir.glob("*.v2.json")),
        "stats": dict(stats), "status_counts": dict(per_family),
        "verdict_totals": verdict_totals,
        "human_review_performed": False,
        "valid_until": valid_until,
    }
    atomic_json(paths["interim"] / "rights-v2.json", result)
    store.set("rights", result)
    return result


def _shift_months(date_iso: str, months: int) -> str:
    year, month, day = (int(x) for x in date_iso.split("-"))
    total = (year * 12 + (month - 1)) + months
    return f"{total // 12:04d}-{total % 12 + 1:02d}-{min(day, 28):02d}"


def open_auto_ledger(root: Path, cfg: dict, store: RunStore) -> "ledger_mod.AutoLedger":
    rights = store.get("rights") or {}
    v2_rel = (rights.get("v2_ledger") or {}).get("path")
    return ledger_mod.AutoLedger(root, baseline_ledger_paths(root),
                                 cfg["rights"]["researched_ledger"], v2_rel)


# ---------------------------------------------------------------------------
# stage: remap — fix unmapped source ids
# ---------------------------------------------------------------------------

def stage_remap(root: Path, cfg: dict, paths: dict[str, Path], store: RunStore,
                ledger: "ledger_mod.AutoLedger") -> dict:
    from . import remap as remap_mod
    result = remap_mod.run(root, cfg, baseline_dir(root, cfg), paths["interim"],
                           ledger)
    store.set("remap", result)
    return result


# ---------------------------------------------------------------------------
# stage: eligibility — stream all blocked-purpose rows through v2 rules
# ---------------------------------------------------------------------------

def stage_eligibility(root: Path, cfg: dict, paths: dict[str, Path], store: RunStore,
                      ledger: "ledger_mod.AutoLedger", limit: int | None = None) -> dict:
    from . import eligibility_v2
    result = eligibility_v2.run(root, cfg, baseline_dir(root, cfg), paths["interim"],
                                ledger, limit=limit)
    store.set("eligibility", {k: v for k, v in result.items() if k != "parts"})
    return result


# ---------------------------------------------------------------------------
# stage: metadata (optional bibliographic search view from AGRIS-style records)
# ---------------------------------------------------------------------------

def stage_metadata(root: Path, cfg: dict, paths: dict, store: RunStore, base_dir: Path) -> dict:
    """Export metadata-only records (titles/abstracts/identifiers) whose source
    has index rights. Streams canonical_records.jsonl once; rows carry no
    full text, so this view can never masquerade as knowledge chunks."""
    from ..data_pipeline.contract import seal as _seal
    from .passes import fresh_writer
    started = time.perf_counter()
    elig = sqlite3.connect(
        f"file:{(paths['interim'] / 'elig-v2.sqlite').as_posix()}?mode=ro", uri=True)
    out = fresh_writer(paths["processed"], "corpus/metadata_search.jsonl",
                       cfg["execution"]["export_shard_rows"])
    stats: Counter = Counter()
    with (base_dir / "canonical_records.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("record_type") != "metadata":
                stats["not_metadata"] += 1
                continue
            rid = record["record_id"]
            hit = elig.execute("SELECT dataset, sid, ok, reasons FROM e WHERE rid=?",
                               (rid,)).fetchone()
            if not hit:
                stats["blocked_index"] += 1
                continue
            dataset, sid, ok, reasons_json = hit
            # Metadata_search is a bibliographic view: the record-state gate
            # (quality_v2_not_candidate) deliberately does not apply, but
            # rights, benchmark exclusion and all other blocks do.
            try:
                reasons = json.loads(reasons_json) if reasons_json and reasons_json != "{}" else {}
            except json.JSONDecodeError:
                reasons = {}
            remaining = [c for c in (reasons.get("index") or [])
                         if not c.startswith("quality_v2_")]
            if remaining:
                stats["blocked_index"] += 1
                continue
            dataset, sid, _ok, _reasons = hit
            content = record.get("content") or {}
            meta = record.get("metadata") or {}
            row = {
                "record_id": rid,
                "dataset": dataset,
                "source_id": sid,
                "source_family": record.get("source_family"),
                "title": content.get("title"),
                "abstract": content.get("text"),
                "language": (record.get("quality", {}).get("rule_signals") or {}).get("language"),
                "identifiers": meta.get("identifiers") or {},
                "creators": meta.get("creators") or [],
                "publisher": meta.get("publisher"),
                "dates": meta.get("dates") or {},
                "upstream_locator": record.get("upstream_locator"),
                "role": "metadata_search_not_knowledge_chunk",
                "protocol_version": "auto-agri-release-v2",
                "human_review_performed": False,
            }
            _seal(row)
            out.write(row)
            stats["accepted"] += 1
    file_stats = out.close()
    elig.close()
    result = {
        "schema_version": "auto-agri-metadata-stage-v2",
        "accepted": stats["accepted"],
        "blocked_index": stats["blocked_index"],
        "not_metadata": stats["not_metadata"],
        "files": {"corpus/metadata_search.jsonl": file_stats},
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    store.set("metadata", {k: v for k, v in result.items() if k != "files"})
    store.set("metadata_files", result["files"])
    return result


# ---------------------------------------------------------------------------
# stage: index
# ---------------------------------------------------------------------------

def stage_index(root: Path, cfg: dict, paths: dict) -> dict:
    from .index_v2 import build_sharded_index
    started = time.perf_counter()
    corpus_path = paths["processed"] / "retrieval" / "retrieval-corpus.jsonl"
    if not corpus_path.exists():
        raise ValueError("retrieval corpus is missing; run the corpus stage first")
    if corpus_path.stat().st_size == 0:
        # Quarantine-only batches still need an audited terminal report. Do not
        # create an empty index manifest that consumers could mistake for ready.
        if (paths["processed"] / "retrieval/index").exists():
            raise ValueError("empty corpus has an existing index; refusing stale state")
        return {"status": "skipped_empty_corpus", "n_docs": 0,
                "reason": "no_eligible_retrieval_chunks", "elapsed_seconds": 0.0}
    manifest_entry = store_get_manifest(paths, "retrieval/retrieval-corpus.jsonl")
    corpus_sha = manifest_entry["sha256"] if manifest_entry else file_hash(corpus_path)
    out_dir = paths["processed"] / "retrieval" / "index"
    if out_dir.exists():
        raise ValueError(f"index directory already exists, refusing overwrite: {out_dir}")
    result = build_sharded_index(
        corpus_path, out_dir,
        k1=1.2, b=0.75, include_unigrams=True,
        corpus_sha256=corpus_sha,
        n_shards=cfg["execution"].get("index_shards", 48),
        cache_mib=cfg["execution"].get("index_cache_mib", 512))
    result["elapsed_seconds"] = round(time.perf_counter() - started, 1)
    return result


def store_get_manifest(paths: dict, rel: str):
    manifest_path = paths["processed"] / "release_manifest.json"
    if manifest_path.exists():
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return (payload.get("files") or {}).get(rel)
    return None


# ---------------------------------------------------------------------------
# stage: export
# ---------------------------------------------------------------------------

REQUIRED_ROLE_FILES = {
    "knowledge_corpus": ["corpus/chunks.jsonl"],
    "retrieval_corpus": ["retrieval/retrieval-corpus.jsonl"],
    "retrieval_index": ["retrieval/index/manifest.json"],
    "ordinary_training": ["training/ordinary_qa_train.jsonl"],
    "evidence_training": ["training/evidence_qa_train.jsonl"],
    "messages_view": ["training/messages_train.jsonl"],
    "automatic_evaluation": ["evaluation/automatic_eval.jsonl"],
    "teacher_distillation": ["training/accepted_teacher_distillation.jsonl"],
}


def _quarantine_aggregate(interim_dir: Path) -> dict:
    """Aggregate quarantine reason codes from the eligibility sidecar."""
    elig = sqlite3.connect(
        f"file:{(interim_dir / 'elig-v2.sqlite').as_posix()}?mode=ro", uri=True)
    totals: Counter = Counter()
    per_dataset: Counter = Counter()
    quarantined_rows = 0
    fully_eligible = 0
    any_purpose_eligible = 0
    for dataset, ok, reasons in elig.execute("SELECT dataset, ok, reasons FROM e"):
        n_ok = ok.count("1")
        if n_ok == 6:
            fully_eligible += 1
            continue
        if n_ok:
            # some purposes usable, others blocked: counted separately so the
            # "quarantined" label stays honest about records that ARE released
            any_purpose_eligible += 1
        quarantined_rows += 1
        per_dataset[dataset or "unknown"] += 1
        try:
            mapping = json.loads(reasons) if reasons and reasons != "{}" else {}
        except json.JSONDecodeError:
            mapping = {}
        for purpose, codes in mapping.items():
            for code in codes:
                totals[f"{purpose}:{code.split(':')[0]}"] += 1
    elig.close()
    return {
        "quarantined_records": quarantined_rows,
        "semantics": ("quarantined_records = 任一用途被阻断的记录数（含已发布但个别用途"
                      "未放行的记录）；fully_eligible_records = 六用途全部放行；"
                      "partially_released = 至少一用途放行且未全部放行"),
        "fully_eligible_records": fully_eligible,
        "partially_released_records": any_purpose_eligible,
        "per_dataset": dict(per_dataset),
        "top_reason_codes": dict(totals.most_common(40)),
    }


def role_row_counts(files: dict, store: "RunStore | None" = None) -> dict:
    counts = {}
    for role, rels in REQUIRED_ROLE_FILES.items():
        total = 0
        if role == "retrieval_index":
            index_result = (store or {}).get("index") if store else None
            total = (index_result or {}).get("n_docs") or 0
        else:
            for rel in rels:
                entry = files.get(rel)
                if entry and entry.get("rows"):
                    total += entry["rows"]
        counts[role] = total
    return counts


def stage_export(root: Path, cfg: dict, paths: dict, store: RunStore, run_id: str) -> dict:
    from .passes import list_release_files
    started = time.perf_counter()
    processed = paths["processed"]
    files = list_release_files(processed)
    required = list(cfg["required_nonempty_roles"])
    role_rows = role_row_counts(files, store)
    role_status = {}
    for role in REQUIRED_ROLE_FILES:
        rows = role_rows.get(role)
        if role in required:
            role_status[role] = "ready" if (rows or 0) > 0 else "empty_required"
        elif role == "teacher_distillation":
            role_status[role] = "skipped"
        else:
            role_status[role] = "ready" if (rows or 0) > 0 else "empty_optional"
    required_empty = [r for r in required if role_status.get(r) != "ready"]
    skipped_roles = {"teacher_distillation":
                     "skipped: teacher gate closed (RAED_TEACHER_ENABLED); no authorized generation this round"}
    limited = bool(store.get("limited"))
    if not required_empty:
        overall = "calibration_only" if limited else "ready"
    elif any(v == "ready" for v in role_status.values()):
        overall = "partial_ready"
    else:
        overall = "no_usable_data"

    quarantine = _quarantine_aggregate(paths["interim"])
    qdir = paths["quarantine"]
    qdir.mkdir(parents=True, exist_ok=True)
    atomic_json(qdir / "quarantine-ledger.json", {
        "schema_version": "auto-agri-quarantine-ledger-v2",
        "policy": "unknown rights / failed rules / unresolved evidence are quarantined, never released",
        "run_id": run_id,
        **quarantine,
    })

    rights = store.get("rights") or {}
    ready = {
        "schema_version": "auto-agri-ready-v2",
        "run_id": run_id,
        "status": overall,
        "calibration_only": limited,
        "roles": role_status,
        "required_roles": required,
        "required_empty": required_empty,
        "skipped": skipped_roles,
        "counts": role_rows,
        "human_review_performed": False,
        "note": ("READY 只表示相应角色在新自动协议（auto-agri-release-v2）下可由程序加载消费；"
                 "机器自动审核不冒称专家验证；不构成课题 R1–R9 验收结论。"
                 if not limited else
                 "本运行带 --limit，仅用于小批校准，不是全量发布，不能按全量完成引用"),
    }
    atomic_json(processed / ("CALIBRATION.json" if limited else "READY.json"), ready)

    provenance_dir = processed / "provenance"
    provenance_dir.mkdir(parents=True, exist_ok=True)
    ledger_rel = (rights.get("v2_ledger") or {}).get("path")
    with (provenance_dir / "source_and_license_refs.jsonl").open("w", encoding="utf-8",
                                                                 newline="\n") as fh:
        if ledger_rel:
            payload = json.loads((root / ledger_rel).read_text(encoding="utf-8"))
            for record in payload["records"]:
                fh.write(dumps({
                    "source_id": record["source_id"],
                    "status": record.get("status"),
                    "rights": record.get("rights"),
                    "license_family": record.get("license_family"),
                    "obligations": record.get("obligations"),
                    "permission_evidence_ref": record.get("permission_evidence_ref"),
                    "audit_ref": record.get("audit_ref"),
                    "human_review_performed": record.get("human_review_performed", False),
                    "review_mode": record.get("review_mode"),
                }) + "\n")

    manifest = {
        "schema_version": "auto-agri-release-manifest-v2",
        "run_id": run_id,
        "release_version": AUTO_RELEASE_VERSION,
        "qualification_version": AUTO_QUALIFICATION_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "baseline": {k: v for k, v in (store.get("binding") or {}).items()
                     if k in ("baseline_run", "baseline_status", "dataset_manifest_sha256")},
        "config_sha256": digest(cfg),
        "code": code_state(root),
        "rights_v2": {k: v for k, v in rights.items() if k != "v2_ledger"},
        "v2_ledger": ledger_rel,
        "stages": {name: store.get(name) for name in
                   ("remap", "eligibility", "corpus", "qa", "metadata", "eval", "index", "audit")},
        "files": files,
        "role_status": role_status,
        "overall_status": overall,
        "teacher_calls": 0,
        "network_calls": 0,
        "limitations": [
            "自动权利查证（auto_verified）不是法律意见，也未经过人工或专家确认（human_review_performed=false）",
            "普通QA为规则核验（格式/条件/安全/去重/拆分/权利），事实正确性未逐条机器验证（uncalibrated）",
            "教师蒸馏支路因门禁关闭而 skipped；R3 保持 0，不计入任何达标口径",
            "评测为自动契约（automatic-eval-v2）；500题为自动处理，非专家金标；受控扰动为派生诊断数据",
            "检索指标为自动测量（自动query/qrels），不构成 R2 验收结果",
            "近重复仅复用基线精确组与已测近邻组，全局语义召回未测量",
        ],
        "generated_at": now(),
    }
    atomic_json(processed / "release_manifest.json", manifest)
    result = {"overall_status": overall, "role_status": role_status,
              "files": len(files), "elapsed_seconds": round(time.perf_counter() - started, 1)}
    store.set("export", result)
    return result


# ---------------------------------------------------------------------------
# stage: audit — independent recount / hash / linkage / consumer checks
# ---------------------------------------------------------------------------

def stage_audit(root: Path, cfg: dict, paths: dict, store: RunStore) -> dict:
    from ..data_pipeline.training import validate_messages_file
    from .index_v2 import ShardedBM25Index
    started = time.perf_counter()
    processed = paths["processed"]
    findings: list[str] = []
    checks: dict[str, object] = {}

    def stream_jsonl(rel: str):
        path = processed / rel
        if not path.exists():
            return
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    yield json.loads(line)

    # 1. corpus: row count, chunk_id uniqueness, source rights, split validity
    corpus_ids = sqlite3.connect(":memory:")
    corpus_ids.execute("CREATE TABLE c(chunk_id TEXT PRIMARY KEY, split TEXT, source_id TEXT)")
    rows = 0
    splits_seen = set()
    bad_source = 0
    for row in stream_jsonl("retrieval/retrieval-corpus.jsonl"):
        rows += 1
        splits_seen.add(row.get("split"))
        try:
            corpus_ids.execute("INSERT INTO c VALUES(?,?,?)",
                               (row["chunk_id"], row.get("split"), row.get("source_id")))
        except sqlite3.IntegrityError:
            findings.append(f"duplicate chunk_id in retrieval corpus: {row['chunk_id']}")
    checks["retrieval_corpus_rows"] = rows
    checks["splits_present"] = sorted(splits_seen)
    n_corpus_ids = corpus_ids.execute("SELECT COUNT(*) FROM c").fetchone()[0]
    if n_corpus_ids != rows:
        findings.append("chunk_id count mismatch in retrieval corpus")

    # 2. QA files: counts, evidence linkage, no train/eval leakage
    qa_rows = 0
    evidence_refs_missing = 0
    ordinary_keys = set()
    for row in stream_jsonl("training/ordinary_qa_train.jsonl"):
        qa_rows += 1
        ordinary_keys.add(question_key(row.get("question") or ""))
        if row.get("split") != "train":
            findings.append(f"ordinary QA with non-train split: {row.get('sample_id')}")
    checks["ordinary_qa_rows"] = qa_rows
    ev_rows = 0
    ev_keys = set()
    for row in stream_jsonl("training/evidence_qa_train.jsonl"):
        ev_rows += 1
        ev_keys.add(question_key(row.get("question") or ""))
        ref = (row.get("evidence") or {}).get("chunk_id")
        if ref:
            hit = corpus_ids.execute("SELECT 1 FROM c WHERE chunk_id=?", (ref,)).fetchone()
            if not hit:
                evidence_refs_missing += 1
        if row.get("split") != "train":
            findings.append(f"evidence QA with non-train split in training file: {row.get('sample_id')}")
    checks["evidence_qa_rows"] = ev_rows
    checks["evidence_refs_missing_from_corpus"] = evidence_refs_missing
    leak = ordinary_keys & ev_keys
    if leak:
        findings.append(f"question overlap between ordinary and evidence training: {len(leak)}")

    # leakage vs the 500 pending evaluation questions
    base = baseline_dir(root, cfg)
    eval_keys = set()
    with (base / "r4_candidates.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                eval_keys.add(question_key(json.loads(line).get("question") or ""))
    overlap = ordinary_keys & eval_keys
    if overlap:
        findings.append(f"training questions overlap pending eval questions: {len(overlap)}")
    checks["train_eval_question_overlap"] = len(overlap)

    # 3. qrels/queries sanity: qrels chunks exist, query ids unique
    qrels_rows = 0
    missing_qrel_chunks = 0
    for row in stream_jsonl("evaluation/qrels.jsonl"):
        qrels_rows += 1
        hit = corpus_ids.execute("SELECT 1 FROM c WHERE chunk_id=?", (row["chunk_id"],)).fetchone()
        if not hit:
            missing_qrel_chunks += 1
    checks["qrels_rows"] = qrels_rows
    checks["qrels_missing_chunks"] = missing_qrel_chunks
    if missing_qrel_chunks:
        findings.append(f"qrels point to chunks outside corpus: {missing_qrel_chunks}")

    # 4. required roles non-empty
    from .passes import list_release_files
    role_rows = role_row_counts(list_release_files(processed), store)
    for role in cfg["required_nonempty_roles"]:
        if not role_rows.get(role):
            findings.append(f"required role {role} is empty")

    # 5. consumer checks
    checks["messages_train"] = validate_messages_file(processed / "training/messages_train.jsonl")
    if (processed / "training/messages_dev.jsonl").exists():
        checks["messages_dev"] = validate_messages_file(processed / "training/messages_dev.jsonl")
    index_dir = processed / "retrieval" / "index"
    if (index_dir / "manifest.json").exists():
        idx = ShardedBM25Index(index_dir)
        sample_hits = idx.search("水稻 稻瘟病 防治", top_k=5)
        checks["index_smoke_query"] = {"hits": len(sample_hits),
                                       "top_chunk_prefix": sample_hits[0].chunk_id[:12] if sample_hits else None}
        idx.close()
    corpus_ids.close()

    audit = {
        "schema_version": "auto-agri-audit-v2",
        "passed": not findings,
        "findings": findings,
        "checks": checks,
        "role_rows": role_rows,
        "human_review_performed": False,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    atomic_json(paths["interim"] / "audit.json", audit)
    store.set("audit", audit)
    return audit


def list_release_files_simple(processed: Path) -> dict:
    files = {}
    for path in processed.rglob("*"):
        if path.is_file() and path.suffix == ".jsonl":
            rel = path.relative_to(processed).as_posix()
            files[rel] = {"rows": sum(1 for _ in path.open("r", encoding="utf-8"))}
    return files


# ---------------------------------------------------------------------------
# stage: report
# ---------------------------------------------------------------------------

def stage_report(root: Path, cfg: dict, paths: dict, store: RunStore, run_id: str) -> dict:
    started = time.perf_counter()
    reports = paths["reports"]
    processed = paths["processed"]
    reports.mkdir(parents=True, exist_ok=True)
    rights = store.get("rights") or {}
    remap = store.get("remap") or {}
    elig = store.get("eligibility") or {}
    corpus = store.get("corpus") or {}
    qa = store.get("qa") or {}
    audit = store.get("audit") or {}
    export = store.get("export") or {}
    binding = store.get("binding") or {}
    role_rows = audit.get("role_rows") or {}

    readiness = {
        "schema_version": "auto-agri-readiness-v2",
        "R1": {"target": ">=1000000 权限合格去重知识片段",
               "accepted_corpus_chunks": role_rows.get("knowledge_corpus", 0),
               "status": "reported_not_accepted",
               "note": "本次为自动协议下的实际可用量；课题 R1 验收口径（含质量与证据范围）不由本轮宣布达标"},
        "R2": {"target": "Hit@5>=0.85",
                   "value": ((store.get("eval") or {}).get("retrieval_auto_report") or {}).get("hit@5", "not_measured"),
               "status": "automatic_measurement_only_not_r2_acceptance"},
        "R3": {"target": ">=20000 且接地率>=90%", "qualified": 0,
               "status": "skipped_teacher_gate_closed",
               "note": "规则/普通QA不计入R3；教师支路本轮 skipped"},
        "R4": {"target": ">=500/4维/农药>=100",
               "automatic_eval_items": (store.get("eval") or {}).get("rows_automatic_eval", 0),
               "status": "automatic_contract_only_not_v1_acceptance",
               "note": "v1 冻结 R4 正式集仍为 0；本轮为 automatic-eval-v2 契约"},
        "R5": "not_measured", "R6": "not_measured",
        "R7": "pending_metric_definition(ADR-0001)",
        "R8": {"deliverables": "in_progress"},
        "R9": {"budget_note": "no spend this round; no paid API, no GPU rental, no teacher calls"},
    }
    atomic_json(reports / "readiness-report.json", readiness)

    summary = {
        "schema_version": "auto-agri-release-summary-v2",
        "run_id": run_id,
        "baseline": binding.get("baseline_run"),
        "baseline_manifest_sha256": binding.get("dataset_manifest_sha256"),
        "code": binding.get("code_state", {}).get("git_sha"),
        "config_sha256": binding.get("config_sha256"),
        "teacher_gate_open": (binding.get("teacher_gate") or {}).get("open"),
        "rights": {
            "v2_ledger": (rights.get("v2_ledger") or {}).get("path"),
            "v2_ledger_sha256": (rights.get("v2_ledger") or {}).get("sha256"),
            "status_counts": rights.get("status_counts"),
            "verdict_totals": rights.get("verdict_totals"),
            "audited_sources": (rights.get("stats") or {}).get("audited"),
            "human_review_performed": False,
        },
        "remap": {k: remap.get(k) for k in ("unmapped_input", "mapped_v2", "ambiguous", "still_unmapped")},
        "eligibility": {k: elig.get(k) for k in ("rows", "eligible_per_purpose",
                                                 "records_with_any_eligible_purpose", "unmapped_rows")},
        "corpus": {k: corpus.get(k) for k in ("accepted", "blocked_index", "blocked_chunk_quality",
                                              "span_samples_reverified", "per_dataset")},
        "qa": {k: qa.get(k) for k in ("ordinary", "evidence")},
        "export": export,
        "audit": {"passed": audit.get("passed"), "findings": audit.get("findings"),
                  "role_rows": role_rows},
        "readiness": readiness,
    }
    atomic_json(reports / "release-summary.json", summary)

    usage = processed / "usage"
    usage.mkdir(parents=True, exist_ok=True)
    (usage / "README.zh-CN.md").write_text("\n".join([
        "# auto-release 数据包使用说明（" + run_id + "）", "",
        "本目录数据由 `auto-agri-release-v2` 自动协议生成：机器权利查证 + 规则质量核验 + 精确span证据，",
        "`human_review_performed=false`；不冒称专家验证；不构成课题 R1–R9 验收结论。", "",
        "## 目录与用途", "",
        "- `corpus/chunks.jsonl` — 知识片段（权限合格、规则质量通过、原文span可回源）；`auto_v2` 字段含用途与依据",
        "- `corpus/metadata_search.jsonl` — 题录检索视图（仅题录元数据，不计知识片段）",
        "- `retrieval/retrieval-corpus.jsonl` — 检索语料视图（chunk_id/doc_id/text/split/source_id）",
        "- `retrieval/index/` — 分片持久 BM25 索引（SQLite 分片，cjk-bigram-v1；`retrieval/index/manifest.json` 为入口）",
        "- `training/ordinary_qa_train.jsonl` — 普通QA训练数据（规则核验，事实性未校准，已披露）",
        "- `training/evidence_qa_train.jsonl` — 证据QA（答案=引用片段原句，char span 可回源，三关通过）",
        "- `training/messages_train.jsonl` / `messages_dev.jsonl` — TRL messages 消费视图",
        "- `evaluation/automatic_eval.jsonl` — 500待审题自动处理结果（automatic-eval-v2 契约）",
        "- `evaluation/perturbations.jsonl` — 受控扰动诊断题（数值×10 变异，声明方法）",
        "- `evaluation/queries.jsonl` / `qrels.jsonl` — 自动检索评测池（非专家金标）",
        "- `provenance/source_and_license_refs.jsonl` — 逐来源权利与义务（含 attribution/ShareAlike 等）",
        "- `READY.json` / `release_manifest.json` — 角色终态与全量清单（真实行数/字节/SHA-256）", "",
        "## 许可义务（使用前必读）", "",
        "- Mxode/Chinese-QA-* 数据为 CC BY-SA 4.0：对外共享派生数据须署名（Mxode）并以 CC BY-SA 4.0 兼容许可开放",
        "- AGRIS（FAO）为 CC BY（3.0 IGO/4.0 版本并存，均已记录）：共享须署名 FAO/AGRIS",
        "- NC 来源（CROP、CMMLU、C-Eval 等）进入数据包的部分仅限非商业用途，义务随 provenance 逐来源记录",
        "- 无权利证据的来源全部隔离：见 `data/quarantine/auto-release/" + run_id + "/quarantine-ledger.json`", "",
        "## 最短使用命令", "",
        "```powershell",
        "$env:PYTHONPATH = 'src'",
        "# 加载普通QA并校验结构",
        "& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli auto-release-load --run-id " + run_id + " --role ordinary_qa --limit 3",
        "# 查询检索索引",
        "& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli auto-release-query --run-id " + run_id + " --query '水稻稻瘟病防治' --top-k 5",
        "# 查看发布清单",
        "& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli auto-release-status --run-id " + run_id + "",
        "```", "",
        "## 限制", "",
        "- 普通QA事实正确性未经独立验证（uncalibrated）；证据QA的答案按构造等于引用原句",
        "- 检索指标为自动测量；R2/R3/R4 正式验收口径未达标、未宣布",
        "- 全局语义近重复召回未测量；剂量类高风险内容已按保守策略隔离",
    ]) + "\n", encoding="utf-8", newline="\n")

    result = {"reports_dir": reports.relative_to(root).as_posix(),
              "usage_readme": (usage / "README.zh-CN.md").relative_to(root).as_posix(),
              "elapsed_seconds": round(time.perf_counter() - started, 1)}
    store.set("report", result)
    return result


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def run(root: Path, config_path: Path, run_id: str, *, stage: str = "all",
        limit: int | None = None) -> dict:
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
        raise ValueError("auto-release run lock exists; check the recorded PID first") from exc
    os.write(fd, dumps({"pid": os.getpid(), "started_at": now()}).encode())
    os.close(fd)
    t0 = time.perf_counter()
    store = RunStore(paths["interim"] / "run-state.sqlite")
    store.set("limited", bool(limit))
    # SQLite spill-over temp files must land on the project drive, not the
    # system drive (documented practice from the v3 full run; the system
    # drive may only have a few GB free).
    tmp_dir = root / "outputs/sqlite-temp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for var in ("TMP", "TEMP", "SQLITE_TMPDIR"):
        os.environ[var] = str(tmp_dir)
    invocation = {"started_at": now(), "argv": sys.argv, "stage": stage,
                  "limit": limit, "exit_code": None}
    results: dict[str, dict] = {}
    try:
        # Seed done-flags for stages that already recorded a duration: stages
        # write their result and stage_seconds atomically at completion, so a
        # recorded duration means the stage finished (crash = no flag).
        for seeded in STAGES:
            if store.get("stage_seconds:" + seeded) is not None and not store.get("done:" + seeded):
                store.set("done:" + seeded, True)
        names = STAGES if stage == "all" else (stage,)
        for name in names:
            if store.get("done:" + name):
                continue
            started = time.perf_counter()
            if name == "bind":
                results["bind"] = stage_bind(root, cfg, paths, store)
            elif name == "rights":
                results["rights"] = stage_rights(root, cfg, paths, store, run_id,
                                                 RUN_DATE_DEFAULT)
            elif name == "remap":
                results["remap"] = stage_remap(root, cfg, paths, store,
                                               open_auto_ledger(root, cfg, store))
            elif name == "eligibility":
                results["eligibility"] = stage_eligibility(root, cfg, paths, store,
                                                           open_auto_ledger(root, cfg, store),
                                                           limit=limit)
            elif name == "corpus":
                from .passes import stage_corpus
                results["corpus"] = stage_corpus(root, cfg, paths, baseline_dir(root, cfg),
                                                 limit=limit)
            elif name == "qa":
                from .passes import stage_qa
                results["qa"] = stage_qa(root, cfg, paths, baseline_dir(root, cfg))
            elif name == "metadata":
                if limit is not None:
                    results["metadata"] = {"skipped": "calibration limit set"}
                    store.set("metadata", results["metadata"])
                else:
                    results["metadata"] = stage_metadata(root, cfg, paths, store,
                                                         baseline_dir(root, cfg))
            elif name == "eval":
                results["eval"] = eval_v2_run(root, cfg, paths, baseline_dir(root, cfg))
            elif name == "index":
                results["index"] = stage_index(root, cfg, paths)
            elif name == "export":
                results["export"] = stage_export(root, cfg, paths, store, run_id)
            elif name == "audit":
                results["audit"] = stage_audit(root, cfg, paths, store)
            elif name == "report":
                results["report"] = stage_report(root, cfg, paths, store, run_id)
            store.set("stage_seconds:" + name, round(time.perf_counter() - started, 3))
            store.set("done:" + name, True)
            if name in ("corpus", "qa", "index", "eval") and name in results:
                store.set(name, results[name])
            check_resources(root, cfg)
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


def eval_v2_run(root: Path, cfg: dict, paths: dict, base_dir: Path) -> dict:
    from . import eval_v2
    result = eval_v2.stage_eval(root, cfg, paths, base_dir)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("configs/auto-release.json"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", choices=("all",) + STAGES, default="all")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args(argv)
    results = run(args.root, args.config, args.run_id, stage=args.stage, limit=args.limit)
    print(dumps(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
