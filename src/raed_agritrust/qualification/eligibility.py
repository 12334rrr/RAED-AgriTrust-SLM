"""Per-record purpose eligibility under the effective ledger, as a sidecar.

The baseline ``blocked_purpose.jsonl`` row stays the immutable prior. This
stage streams it once and writes a sharded sidecar that (a) replaces only the
rights-derived reason codes with the effective-ledger verdict and (b) applies
review-view upgrades (real two-reviewer human agreement) for quality and
evidence blocks. Every non-rights block — quality pending expert, claims
support pending, benchmark exclusion, three-filters — survives untouched, so
no record can become index/train/distill eligible without real review work.
"""
from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from ..data_pipeline.contract import digest
from ..data_pipeline.exports import Writer
from . import ELIGIBILITY_SCHEMA, RIGHTS_REASON_PREFIXES
from .ledger import EffectiveLedger

AMBIGUOUS_DROP = "source_unmapped_or_ambiguous"
CONFLICT_PREFIX = "source_ledger_conflict"
CHECKPOINT_ROWS = 200_000


def build_record_map(root: Path, baseline_dir: Path, run_db_path: Path,
                     ledger: EffectiveLedger, dataset_urls: dict[str, str],
                     crawl_logs: list[str]) -> dict:
    """rid -> (dataset, source_id, ambiguous) for every canonical record.

    Lives in a run-local sqlite; the baseline snapshot is opened read-only
    with immutable=1 (it is a finished, COMPLETED-marked snapshot).
    """
    if run_db_path.exists():
        run_db_path.unlink()
    for suffix in ("-wal", "-shm"):
        extra = run_db_path.with_name(run_db_path.name + suffix)
        if extra.exists():
            extra.unlink()
    db = sqlite3.connect(run_db_path.resolve().as_uri(), uri=True)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE recmap(rid TEXT PRIMARY KEY, dataset TEXT NOT NULL, sid TEXT, ambiguous INTEGER NOT NULL)")
    # The baseline opens attached read-only+immutable: it is a COMPLETED snapshot.
    db.execute("ATTACH DATABASE ? AS base",
               (((baseline_dir / "state.sqlite").resolve().as_uri() + "?mode=ro&immutable=1"),))
    mapping = ledger.dataset_mapping(dataset_urls)
    # One full scan of base.records instead of one scan per dataset: the baseline
    # is read-only (no index creation possible) and the records table is tens of GB.
    ds_by_source = {name: sid for name, sid in mapping.items() if name != "CrawledWeb"}
    per_dataset = {name: {"records": 0, "source_id": sid} for name, sid in ds_by_source.items()}
    batch = []
    for rid, source in db.execute("SELECT rid, source FROM base.records"):
        if source == "CrawledWeb":
            continue  # mapped per-record from the crawl logs below
        sid = ds_by_source.get(source)
        if sid is None:
            continue  # source not mapped by the effective ledger: stays unmapped
        batch.append((rid, source, sid, 0))
        per_dataset[source]["records"] += 1
        if len(batch) >= 500_000:
            db.executemany("INSERT OR IGNORE INTO recmap VALUES(?,?,?,?)", batch)
            batch.clear()
    if batch:
        db.executemany("INSERT OR IGNORE INTO recmap VALUES(?,?,?,?)", batch)
        batch.clear()
    # CrawledWeb: per-file mapping from the crawl logs, exactly like normalize did.
    path_sources: dict[str, list[str]] = defaultdict(list)
    for rel in crawl_logs:
        log_path = root / rel
        if not log_path.exists():
            continue
        for line in log_path.open(encoding="utf-8"):
            row = json.loads(line)
            entries = row.get("records") if isinstance(row.get("records"), list) else [row]
            for url_entry in entries:
                sids = url_entry.get("source_ids") or ([url_entry["source_id"]] if url_entry.get("source_id") else [])
                snap = url_entry.get("snapshot") or url_entry.get("path") or ""
                if snap and sids:
                    path_sources[snap.replace("\\", "/")].extend(str(s) for s in sids)
    rows = []
    for rid, path in db.execute(
            "SELECT rid,json_extract(payload,'$.path') FROM base.links WHERE source='CrawledWeb' AND rid IS NOT NULL"):
        sids = sorted(set(path_sources.get((path or "").replace("\\", "/"), [])))
        if len(sids) == 1:
            rows.append((rid, "CrawledWeb", sids[0], 0))
        elif len(sids) > 1:
            rows.append((rid, "CrawledWeb", None, 1))
        else:
            rows.append((rid, "CrawledWeb", None, 0))
    db.executemany("INSERT OR IGNORE INTO recmap VALUES(?,?,?,?)", rows)
    db.commit()
    total = db.execute("SELECT count(*) FROM recmap").fetchone()[0]
    unmapped = db.execute("SELECT count(*) FROM recmap WHERE sid IS NULL AND dataset!='CrawledWeb'").fetchone()[0]
    ambiguous = db.execute("SELECT count(*) FROM recmap WHERE ambiguous=1").fetchone()[0]
    per_dataset["CrawledWeb"] = {"records": db.execute(
        "SELECT count(*) FROM main.recmap WHERE dataset='CrawledWeb'").fetchone()[0], "source_id": "per-record"}
    db.execute("DETACH DATABASE base")
    db.close()
    return {"records_mapped": total, "records_unmapped_nonweb": unmapped,
            "records_ambiguous": ambiguous, "dataset_mapping": mapping,
            "crawledweb_path_mappings": len(path_sources), "per_dataset": per_dataset}


def _purpose_codes(decision: dict, purpose: str) -> set[str]:
    codes = decision["purposes"].get(purpose, {}).get("reason_codes", [])
    return {c for c in codes if c.startswith(RIGHTS_REASON_PREFIXES)
            or c.startswith(CONFLICT_PREFIX) or c == "source_unmapped"}


def run(root: Path, cfg: dict, baseline_dir: Path, run_db_path: Path, ledger: EffectiveLedger,
        out_dir: Path, upgrades: dict[str, dict] | None = None,
        evidence_upgrades: set | None = None) -> dict:
    upgrades = upgrades or {}
    evidence_upgrades = evidence_upgrades or set()
    review_version = cfg["review_version"]
    out_dir.mkdir(parents=True, exist_ok=True)
    resume_path = out_dir / "eligibility-resume.json"
    start = 0
    parts: list[dict] = []
    if resume_path.exists():
        state = json.loads(resume_path.read_text(encoding="utf-8"))
        start, parts = state["lines_processed"], state.get("parts", [])
    writer: Writer | None = None
    shard_rows = cfg["execution"]["export_shard_rows"]

    def open_writer(first_line: int) -> Writer:
        name = ("eligibility-sidecar.jsonl" if first_line == 0
                else f"eligibility-sidecar-from-{first_line:010d}.jsonl")
        return Writer(out_dir / name, shard_rows)

    db = sqlite3.connect(run_db_path)
    purposes_counts = {p: Counter() for p in
                       ("download", "index", "train", "distill", "redistribute", "external_teacher")}
    per_dataset: dict[str, Counter] = defaultdict(Counter)
    changed = eligible_any = rows = 0
    sid_cache: dict[tuple, tuple[set, str]] = {}
    with (baseline_dir / "blocked_purpose.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if rows < start:
                rows += 1
                continue
            if writer is None:
                writer = open_writer(rows)
            row = json.loads(line)
            rid = row["record_id"]
            lookup = db.execute(
                "SELECT dataset,sid,ambiguous FROM recmap WHERE rid=?", (rid,)).fetchone()
            dataset, sid, ambiguous = lookup if lookup else ("unknown", None, 0)
            cache_key = (sid, bool(ambiguous))
            if cache_key not in sid_cache:
                decision = ledger.decisions([sid] if sid else [])
                flat = {c for p in decision["purposes"].values() for c in p["reason_codes"]
                        if c.startswith(RIGHTS_REASON_PREFIXES) or c.startswith(CONFLICT_PREFIX)}
                sid_cache[cache_key] = (flat, decision["decision_ref"])
            rights_flat, decision_ref = sid_cache[cache_key]
            new_purposes = {}
            any_eligible = False
            for purpose, base in row["purposes"].items():
                codes: set[str] = set()
                for code in base["reason_codes"]:
                    rights_derived = code.startswith(RIGHTS_REASON_PREFIXES)
                    ambiguous_code = code == AMBIGUOUS_DROP
                    if rights_derived or ambiguous_code:
                        # Resolved mappings drop the old rights code; the current
                        # ledger verdict is added below, so nothing is swallowed.
                        continue
                    codes.add(code)
                codes |= _purpose_codes(ledger.decisions([sid] if sid else []), purpose)
                if ambiguous:
                    codes.add(AMBIGUOUS_DROP)
                if rid in upgrades:
                    codes.discard("quality_pending_expert")
                if rid in evidence_upgrades:
                    codes.discard("claims_support_pending")
                verdict = {"eligible": not codes, "reason_codes": sorted(codes)}
                new_purposes[purpose] = verdict
                any_eligible = any_eligible or verdict["eligible"]
                purposes_counts[purpose]["eligible" if verdict["eligible"] else "blocked"] += 1
                for code in verdict["reason_codes"]:
                    purposes_counts[purpose]["reason:" + code.split(":", 1)[0]] += 1
            is_changed = new_purposes != row["purposes"]
            changed += is_changed
            eligible_any += any_eligible
            per_dataset[dataset]["records"] += 1
            per_dataset[dataset]["eligible_any"] += any_eligible
            per_dataset[dataset]["changed"] += is_changed
            writer.write({"schema_version": ELIGIBILITY_SCHEMA, "record_id": rid,
                          "dataset": dataset, "source_id": sid,
                          "review_version": review_version,
                          "purposes": new_purposes,
                          "changed_from_baseline": is_changed,
                          "decision_ref": digest([rid, review_version, new_purposes])})
            rows += 1
            if rows % CHECKPOINT_ROWS == 0:
                db.commit()
                parts.append(writer.close())
                resume = {"lines_processed": rows, "parts": parts}
                tmp = resume_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(resume), encoding="utf-8")
                os.replace(tmp, resume_path)
                writer = open_writer(rows)
    if writer is not None:
        info = writer.close()
        parts.append({**info, "first_line": start if start else 0})
    db.close()
    resume_path.unlink(missing_ok=True)
    return {"rows": rows - start, "total_lines_seen": rows,
            "changed_from_baseline": changed, "records_with_any_eligible_purpose": eligible_any,
            "purposes": {p: dict(c) for p, c in purposes_counts.items()},
            "per_dataset": {k: dict(v) for k, v in sorted(per_dataset.items())},
            "parts": parts, "review_upgrades_applied": len(upgrades),
            "evidence_upgrades_applied": len(evidence_upgrades)}
