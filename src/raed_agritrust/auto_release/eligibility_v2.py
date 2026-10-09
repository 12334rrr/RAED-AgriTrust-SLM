"""Stream all 5,337,025 baseline records through the v2 acceptance rules.

Outputs one SQLite sidecar (``elig-v2.sqlite``) keyed by record id:

    e(rid TEXT PRIMARY KEY, dataset TEXT, sid TEXT, ok TEXT, reasons TEXT)

``ok`` is a 6-character bitstring in ``sources.PURPOSES`` order (1 = the v2
rules make the record eligible for that purpose); ``reasons`` holds the
compact JSON map of non-empty reason-code lists. This sidecar is the single
join point consumed by the corpus and QA stages, so no downstream stage ever
touches the 47 GB baseline store again.

The record state (``content_candidate``/``needs_review``/...) and the
benchmark/risk flags come from a one-time projection scan of the baseline
store into ``rstate.sqlite`` (binding-checked, rebuilt when the baseline
file or code version changes). The projection selects only the leading
columns, so SQLite never decodes the payload blobs.

Checkpoints: the stream writes a resume marker every ``checkpoint_rows``
lines (line count only — the stream is replayed from the start and rows up
to the marker are skipped, matching v1 eligibility semantics).
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter
from pathlib import Path

from ..data_pipeline.contract import digest
from .protocol import purpose_decision_v2

CHECKPOINT_ROWS = 200_000
PURPOSE_ORDER = ("download", "index", "train", "distill", "redistribute", "external_teacher")


def _build_rstate(root: Path, base_dir: Path, interim_dir: Path, code_tag: str) -> Path:
    """Project (rid, state, benchmark, risk) out of the baseline store once."""
    out = interim_dir / "rstate.sqlite"
    state_path = base_dir / "state.sqlite"
    binding = digest([state_path.name, state_path.stat().st_size, code_tag])
    if out.exists():
        db = sqlite3.connect(out)
        row = db.execute("SELECT value FROM meta WHERE key='binding'").fetchone()
        db.close()
        if row and row[0] == binding:
            return out
        out.unlink()
    db = sqlite3.connect(out)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("CREATE TABLE r(rid TEXT PRIMARY KEY, state TEXT NOT NULL, "
               "benchmark INTEGER NOT NULL, risk INTEGER NOT NULL)")
    src = sqlite3.connect(
        f"file:{state_path.as_posix()}?mode=ro&immutable=1", uri=True)
    src.execute(f"PRAGMA cache_size=-{64 * 1024}")
    batch: list[tuple[str, str, int, int]] = []
    n = 0
    for rid, state, benchmark, risk in src.execute(
            "SELECT rid, state, benchmark, risk FROM records"):
        batch.append((rid, state, benchmark, risk))
        n += 1
        if len(batch) >= 100_000:
            db.executemany("INSERT OR REPLACE INTO r VALUES(?,?,?,?)", batch)
            batch.clear()
    if batch:
        db.executemany("INSERT OR REPLACE INTO r VALUES(?,?,?,?)", batch)
    src.close()
    db.execute("INSERT INTO meta VALUES('binding',?)", (binding,))
    db.execute("INSERT INTO meta VALUES('rows',?)", (str(n),))
    db.commit()
    db.close()
    return out


def _load_remap(interim_dir: Path) -> dict[str, tuple[str, str]]:
    remap_path = interim_dir / "remap" / "remap-v2.jsonl"
    if not remap_path.exists():
        return {}
    overrides: dict[str, tuple[str, str]] = {}
    with remap_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            overrides[row["rid"]] = (row["dataset"], row["sid"])
    return overrides


def run(root: Path, cfg: dict, base_dir: Path, interim_dir: Path, ledger,
        limit: int | None = None) -> dict:
    started = time.perf_counter()
    interim_dir.mkdir(parents=True, exist_ok=True)
    code_tag = digest(["elig-v2", root.name])
    rstate_path = _build_rstate(root, base_dir, interim_dir, code_tag)
    remap_overrides = _load_remap(interim_dir)

    recmap = sqlite3.connect(
        f"file:{(root / 'data/interim/qualification' / cfg['prior_qualification_run'] / 'recmap.sqlite').as_posix()}?mode=ro",
        uri=True)
    rstate = sqlite3.connect(f"file:{rstate_path.as_posix()}?mode=ro", uri=True)
    out_path = interim_dir / "elig-v2.sqlite"
    if out_path.exists():
        out_path.unlink()
    out = sqlite3.connect(out_path)
    out.execute("PRAGMA journal_mode=OFF")
    out.execute("PRAGMA synchronous=NORMAL")
    out.execute("CREATE TABLE e(rid TEXT PRIMARY KEY, dataset TEXT, sid TEXT, "
                "ok TEXT NOT NULL, reasons TEXT NOT NULL)")

    blocked = base_dir / "blocked_purpose.jsonl"
    total_lines = 0
    eligible_counts: Counter = Counter()
    dataset_stats: dict[str, Counter] = {}
    source_eligible: Counter = Counter()
    any_eligible = 0
    unmapped_rows = 0
    batch: list[tuple[str, str, str, str, str]] = []
    pending = 0

    resume_path = interim_dir / "eligibility-v2-resume.json"
    start_line = 0
    if resume_path.exists():
        start_line = json.loads(resume_path.read_text(encoding="utf-8"))["lines_processed"]

    with blocked.open("r", encoding="utf-8") as fh:
        for line in fh:
            total_lines += 1
            if total_lines <= start_line:
                continue
            if limit is not None and (total_lines - start_line) > limit:
                total_lines -= 1
                break
            row = json.loads(line)
            rid = row["record_id"]
            hit = recmap.execute(
                "SELECT dataset, sid FROM recmap WHERE rid=?", (rid,)).fetchone()
            dataset, sid = (hit if hit else ("unknown", None))
            if (not sid) and rid in remap_overrides:
                dataset, sid = remap_overrides[rid]
            if not sid:
                unmapped_rows += 1
            state_row = rstate.execute(
                "SELECT state, benchmark, risk FROM r WHERE rid=?", (rid,)).fetchone()
            if state_row:
                state, benchmark, risk = state_row[0], bool(state_row[1]), bool(state_row[2])
            else:
                state, benchmark, risk = "unknown", False, False
            decision = ledger.decisions([sid] if sid else [])
            purposes = purpose_decision_v2(
                rights_purposes=decision["purposes"], state=state,
                benchmark=benchmark, risk=risk)
            ok = "".join("1" if purposes[p]["eligible"] else "0" for p in PURPOSE_ORDER)
            reasons = {p: codes for p, codes in
                       ((p, purposes[p]["reason_codes"]) for p in PURPOSE_ORDER) if codes}
            batch.append((rid, dataset, sid or "", ok,
                          json.dumps(reasons, ensure_ascii=False, sort_keys=True)
                          if reasons else "{}"))
            n_eligible = ok.count("1")
            if n_eligible:
                any_eligible += 1
                if sid:
                    source_eligible[sid] += 1
            for i, p in enumerate(PURPOSE_ORDER):
                if ok[i] == "1":
                    eligible_counts[p] += 1
            stats = dataset_stats.setdefault(dataset or "unknown", Counter())
            stats["rows"] += 1
            if n_eligible:
                stats["any_eligible"] += 1
            pending += 1
            if pending >= 20_000:
                out.executemany("INSERT OR REPLACE INTO e VALUES(?,?,?,?,?)", batch)
                batch.clear()
                pending = 0
            if total_lines % CHECKPOINT_ROWS == 0:
                out.commit()
                if batch:
                    out.executemany("INSERT OR REPLACE INTO e VALUES(?,?,?,?,?)", batch)
                    batch.clear()
                    pending = 0
                tmp = resume_path.with_suffix(".json.partial")
                tmp.write_text(json.dumps({"lines_processed": total_lines}),
                               encoding="utf-8")
                tmp.replace(resume_path)
    if batch:
        out.executemany("INSERT OR REPLACE INTO e VALUES(?,?,?,?,?)", batch)
        batch.clear()
    out.execute("CREATE INDEX idx_e_sid ON e(sid)")
    out.execute("CREATE INDEX idx_e_dataset ON e(dataset)")
    out.commit()
    if resume_path.exists():
        resume_path.unlink()
    recmap.close()
    rstate.close()
    out.close()

    result = {
        "schema_version": "auto-agri-eligibility-sidecar-v2",
        "rows": total_lines - start_line,
        "resumed_from_line": start_line,
        "limited": bool(limit),
        "limit": limit,
        "eligible_per_purpose": dict(eligible_counts),
        "records_with_any_eligible_purpose": any_eligible,
        "unmapped_rows": unmapped_rows,
        "per_dataset": {k: dict(v) for k, v in sorted(dataset_stats.items())},
        "sources_with_eligible_records": len(source_eligible),
        "top_sources_by_eligible": dict(source_eligible.most_common(20)),
        "sidecar": out_path.relative_to(root).as_posix(),
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }
    (interim_dir / "eligibility-v2-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result
