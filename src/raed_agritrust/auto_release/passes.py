"""Streaming materialization passes: knowledge corpus and QA training data.

``stage_corpus`` consumes ``candidate_chunks.jsonl`` (1,487,662 unique
passages) joined against the v2 eligibility sidecar, re-checks chunk-level
quality rules, and writes the accepted knowledge corpus plus the retrieval
view. A deterministic sample of accepted chunks is re-verified against the
parent normalized text (exact slice equality) as a regression check on top
of the baseline validation attestation.

``stage_qa`` produces the two QA classes (ordinary / evidence) with their
three-filter verdicts, message views and the automatic retrieval-evaluation
pool. Nothing enters training without: purpose-eligible rights, rule
quality pass, dedupe, split discipline and (for evidence QA) the frozen
three-way filter.

Restart semantics: both passes are restartable, not mid-stream resumable —
on restart they recreate their own output files from scratch (only files
inside this run's own directories are touched; baseline data is read-only).
The corpus pass keeps a line checkpoint purely to skip re-reading on the
happy path; the QA pass always replays fully because its outputs interleave
dedupe state.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import zlib
import sqlite3
import time
from collections import Counter
from pathlib import Path

from ..data_pipeline.contract import digest, question_key, seal, validate_chunk
from ..data_pipeline.exports import Writer
from ..data_pipeline.training import SYSTEM
from .protocol import high_risk_text, quality_v2_codes_for_text
from .qa_build import (PATTERNS_VERSION, apply_three_filters, generate_extractive_qa,
                       make_evidence_item)

SPAN_SAMPLE_EVERY = 64
CHECKPOINT_ROWS = 200_000
PURPOSE_BIT = {"download": 0, "index": 1, "train": 2, "distill": 3,
               "redistribute": 4, "external_teacher": 5}


def _open_elig(interim_dir: Path) -> sqlite3.Connection:
    elig_path = interim_dir / "elig-v2.sqlite"
    if not elig_path.exists():
        raise ValueError("eligibility sidecar missing; run the eligibility stage first")
    return sqlite3.connect(f"file:{elig_path.as_posix()}?mode=ro", uri=True)


def _resume_marker(path: Path) -> int:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["lines_processed"]
    return 0


def _write_resume(path: Path, lines: int):
    tmp = path.with_suffix(".json.partial")
    tmp.write_text(json.dumps({"lines_processed": lines}), encoding="utf-8")
    tmp.replace(path)


def fresh_writer(processed: Path, rel: str, shard_rows: int) -> Writer:
    """A Writer whose target file and shards start clean (restart safety)."""
    path = processed / rel
    shards = path.parent / ("." + path.name + ".shards")
    if shards.exists():
        shutil.rmtree(shards)
    if path.exists():
        path.unlink()
    return Writer(path, shard_rows)


def count_jsonl_rows(path: Path) -> int:
    rows = 0
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows += 1
    return rows


def list_release_files(processed: Path) -> dict:
    """Real per-file rows / bytes / SHA-256 for every released artifact."""
    files: dict[str, dict] = {}
    if not processed.exists():
        return files
    for path in sorted(processed.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(processed).as_posix()
        # Skip Writer shard working directories (hidden `.<name>.shards/`):
        # their content is byte-identical to the assembled release files and
        # must not appear as separate release artifacts.
        if any(part.startswith(".") for part in Path(rel).parts[:-1]):
            continue
        if path.name.startswith("."):
            continue
        if path.name == "READY.json" or path.name == "release_manifest.json":
            continue
        entry = {"path": rel, "bytes": path.stat().st_size}
        if path.suffix == ".jsonl":
            entry["rows"] = count_jsonl_rows(path)
            entry["role"] = ("formal" if not rel.startswith("usage")
                             else "documentation")
        elif path.suffix == ".sqlite":
            entry["role"] = "index"
            try:
                db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
                tables = {r[0] for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
                if "docs" in tables:
                    entry["rows"] = db.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
                db.close()
            except sqlite3.Error:
                pass
        elif path.suffix == ".json":
            entry["role"] = "manifest"
        elif path.suffix == ".md":
            entry["role"] = "documentation"
        else:
            entry["role"] = "other"
        h = hashlib.sha256()
        with path.open("rb") as fh:
            while block := fh.read(1 << 20):
                h.update(block)
        entry["sha256"] = h.hexdigest()
        files[rel] = entry
    return files


# ---------------------------------------------------------------------------
# corpus
# ---------------------------------------------------------------------------

def stage_corpus(root: Path, cfg: dict, paths: dict, base_dir: Path,
                 limit: int | None = None) -> dict:
    started = time.perf_counter()
    interim = paths["interim"]
    processed = paths["processed"]
    elig = _open_elig(interim)
    state_db = sqlite3.connect(
        f"file:{(base_dir / 'state.sqlite').as_posix()}?mode=ro&immutable=1", uri=True)

    corpus_out = fresh_writer(processed, "corpus/chunks.jsonl",
                              cfg["execution"]["export_shard_rows"])
    retrieval_out = fresh_writer(processed, "retrieval/retrieval-corpus.jsonl",
                                 cfg["execution"]["export_shard_rows"])

    blocked = base_dir / "candidate_chunks.jsonl"
    resume_path = interim / "corpus-resume.json"
    start_line = _resume_marker(resume_path)
    stats = Counter()
    span_failures: list[str] = []
    span_checked = 0
    per_dataset: Counter = Counter()
    lines = 0

    for line in blocked.open("r", encoding="utf-8"):
        lines += 1
        if lines <= start_line:
            continue
        chunk = json.loads(line)
        rid = chunk["record_id"]
        hit = elig.execute("SELECT dataset, sid, ok FROM e WHERE rid=?",
                           (rid,)).fetchone()
        if not hit:
            stats["parent_not_in_sidecar"] += 1
            continue
        dataset, sid, ok = hit
        if ok[PURPOSE_BIT["index"]] != "1":
            stats["blocked_index"] += 1
            continue
        text = chunk.get("text") or ""
        extra = quality_v2_codes_for_text(text)
        if high_risk_text(text):
            extra.append("quality_v2_high_risk_missing_conditions")
        if extra:
            stats["blocked_chunk_quality"] += 1
            continue
        span_ok = False
        if stats["accepted"] % SPAN_SAMPLE_EVERY == 0:
            row = state_db.execute("SELECT payload FROM records WHERE rid=?",
                                   (rid,)).fetchone()
            if row is not None:
                record = json.loads(zlib.decompress(bytes(row[0])).decode("utf-8"))
                # The records-table payload keeps the normalize-time split
                # ('unassigned'); the authoritative final split lives in
                # split_groups. Verify the chunk against BOTH: the stored
                # split must equal the current split_groups value.
                split_row = state_db.execute(
                    "SELECT split FROM split_groups WHERE family=?",
                    (chunk["source_family"],)).fetchone()
                if split_row:
                    record = dict(record)
                    record["split"] = split_row[0]
                full_text = (record.get("content") or {}).get("text") or ""
                s, e = chunk["char_start"], chunk["char_end"]
                span_ok = (0 <= s < e <= len(full_text)) and full_text[s:e] == text
                try:
                    validate_chunk(chunk, record)
                except Exception as exc:  # noqa: BLE001 - recorded, never raised
                    span_ok = False
                    if len(span_failures) < 20:
                        span_failures.append(f"{chunk['chunk_id']}: {exc}")
                span_checked += 1
                if not span_ok:
                    stats["blocked_span_recheck"] += 1
                    continue
        v2_row = dict(chunk)
        v2_row["auto_v2"] = {
            "protocol_version": "auto-agri-qualification-v2",
            "dataset": dataset,
            "purpose_eligible": {"index": True, "train": ok[PURPOSE_BIT["train"]] == "1"},
            "review_basis": "structured_rule_checked+baseline_span_attestation",
            "human_review_performed": False,
            "span_reverified": bool(span_ok),
        }
        seal(v2_row)
        corpus_out.write(v2_row)
        retrieval_row = {
            "chunk_id": chunk["chunk_id"], "doc_id": chunk["doc_id"], "text": text,
            "split": chunk["split"], "source_id": chunk.get("source_id"),
            "title_path": chunk.get("title_path") or [], "position": chunk.get("position"),
        }
        seal(retrieval_row)
        retrieval_out.write(retrieval_row)
        stats["accepted"] += 1
        per_dataset[dataset] += 1
        if limit is not None and stats["accepted"] >= limit:
            break
        if lines % CHECKPOINT_ROWS == 0:
            _write_resume(resume_path, lines)
    corpus_stats = corpus_out.close()
    retrieval_stats = retrieval_out.close()
    _write_resume(resume_path, lines)
    state_db.close()
    elig.close()

    return {
        "schema_version": "auto-agri-corpus-stage-v2",
        "input_rows": lines - start_line,
        "resumed_from_line": start_line,
        "accepted": stats["accepted"],
        "blocked_index": stats["blocked_index"],
        "blocked_chunk_quality": stats["blocked_chunk_quality"],
        "blocked_span_recheck": stats["blocked_span_recheck"],
        "span_samples_reverified": span_checked,
        "span_failures": span_failures,
        "per_dataset": dict(per_dataset),
        "files": {
            "corpus/chunks.jsonl": corpus_stats,
            "retrieval/retrieval-corpus.jsonl": retrieval_stats,
        },
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }


# ---------------------------------------------------------------------------
# qa
# ---------------------------------------------------------------------------

def stage_qa(root: Path, cfg: dict, paths: dict, base_dir: Path) -> dict:
    started = time.perf_counter()
    interim = paths["interim"]
    processed = paths["processed"]
    elig = _open_elig(interim)
    state_db = sqlite3.connect(
        f"file:{(base_dir / 'state.sqlite').as_posix()}?mode=ro&immutable=1", uri=True)

    eval_keys: set[str] = set()
    with (base_dir / "r4_candidates.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                eval_keys.add(question_key(json.loads(line).get("question") or ""))

    ordinary_out = fresh_writer(processed, "training/ordinary_qa_train.jsonl",
                                cfg["execution"]["export_shard_rows"])
    messages_out = fresh_writer(processed, "training/messages_train.jsonl",
                                cfg["execution"]["export_shard_rows"])
    evidence_out = fresh_writer(processed, "training/evidence_qa_train.jsonl",
                                cfg["execution"]["export_shard_rows"])
    dev_out = fresh_writer(processed, "training/messages_dev.jsonl",
                           cfg["execution"]["export_shard_rows"])
    queries_out = fresh_writer(processed, "evaluation/queries.jsonl",
                               cfg["execution"]["export_shard_rows"])
    qrels_out = fresh_writer(processed, "evaluation/qrels.jsonl",
                             cfg["execution"]["export_shard_rows"])

    dedupe_path = interim / "qa-dedupe.sqlite"
    if dedupe_path.exists():
        dedupe_path.unlink()
    dedupe = sqlite3.connect(dedupe_path)
    dedupe.execute("PRAGMA journal_mode=OFF")
    dedupe.execute("CREATE TABLE q(key TEXT PRIMARY KEY, sample_id TEXT)")
    o_stats: Counter = Counter()
    e_stats: Counter = Counter()
    filter_rejects: Counter = Counter()
    uncommitted = 0

    # ---- ordinary QA (existing candidates, e.g. CC BY-SA 4.0 Mxode) ----
    ordinary_path = base_dir / "ordinary_qa_candidates.jsonl"
    for line in ordinary_path.open("r", encoding="utf-8"):
        qa = json.loads(line)
        rid = qa["record_id"]
        o_stats["seen"] += 1
        if qa.get("benchmark_or_eval_origin"):
            o_stats["blocked_benchmark"] += 1
            continue
        hit = elig.execute("SELECT dataset, sid, ok FROM e WHERE rid=?", (rid,)).fetchone()
        if not hit or hit[2][PURPOSE_BIT["train"]] != "1":
            o_stats["blocked_rights_or_quality"] += 1
            continue
        dataset, sid, _ok = hit
        qk = question_key(qa.get("question") or "")
        if not qk:
            o_stats["blocked_empty_question"] += 1
            continue
        if qk in eval_keys:
            o_stats["blocked_eval_leak"] += 1
            continue
        try:
            dedupe.execute("INSERT INTO q VALUES(?,?)", (qk, rid))
        except sqlite3.IntegrityError:
            o_stats["blocked_duplicate_question"] += 1
            continue
        uncommitted += 1
        if uncommitted >= 10000:
            dedupe.commit()
            uncommitted = 0
        if qa.get("split") != "train":
            o_stats["held_out_non_train"] += 1
            continue
        row = {
            "sample_id": rid,
            "question": qa["question"], "answer": qa["answer"],
            "source_family": qa.get("source_family"), "dataset": dataset,
            "source_id": sid, "split": "train",
            "counts_as_r3": False,
            "qa_class": "ordinary",
            "review_basis": "structured_rule_checked",
            "human_review_performed": False,
            "factuality": "uncalibrated_rule_checks_only",
            "protocol_version": "auto-agri-release-v2",
        }
        seal(row)
        ordinary_out.write(row)
        messages_out.write({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": qa["question"]},
            {"role": "assistant", "content": qa["answer"]},
        ], "sample_id": rid, "qa_class": "ordinary"})
        o_stats["accepted"] += 1
    dedupe.commit()

    # ---- evidence QA (rule-extractive, span-cited, three-filtered) ----
    corpus_path = processed / "corpus" / "chunks.jsonl"
    if not corpus_path.exists():
        raise ValueError("corpus/chunks.jsonl missing; run the corpus stage first")
    chunk_text_cache: dict[str, str] = {}
    for line in corpus_path.open("r", encoding="utf-8"):
        chunk = json.loads(line)
        text = chunk.get("text") or ""
        if not _mostly_cjk(text):
            e_stats["skipped_non_cjk"] += 1
            continue
        samples = generate_extractive_qa(
            text, chunk_id=chunk["chunk_id"], char_start=chunk["char_start"])
        if not samples:
            continue
        row = state_db.execute("SELECT payload FROM records WHERE rid=?",
                               (chunk["record_id"],)).fetchone()
        if row is None:
            e_stats["parent_missing"] += 1
            continue
        record = json.loads(zlib.decompress(bytes(row[0])).decode("utf-8"))
        full_text = (record.get("content") or {}).get("text") or ""
        chunk_text_cache[chunk["chunk_id"]] = text
        for s in samples:
            e_stats["generated"] += 1
            cs, ce = s["char_start"], s["char_end"]
            if not (0 <= cs < ce <= len(full_text)) or full_text[cs:ce] != s["answer"]:
                e_stats["blocked_parent_span"] += 1
                continue
            item, payload = make_evidence_item(
                sample_id=digest([chunk["chunk_id"], cs, ce]),
                question=s["question"], answer=s["answer"],
                chunk_id=chunk["chunk_id"], context=text,
                source_family=chunk["source_family"], split=chunk["split"])
            verdict = apply_three_filters(
                item, chunk_text_cache,
                claim_bigram_min_overlap=cfg["filters"]["claim_bigram_min_overlap"])
            if not verdict["accepted"]:
                for v in verdict["verdicts"].values():
                    if not v["passed"]:
                        filter_rejects[v["code"]] += 1
                e_stats["blocked_three_filters"] += 1
                continue
            base_row = {
                "sample_id": item.item_id,
                "question": s["question"], "answer": s["answer"],
                "evidence": {"chunk_id": chunk["chunk_id"],
                             "doc_id": chunk["doc_id"],
                             "char_start": cs, "char_end": ce,
                             "text_sha256": chunk["text_sha256"],
                             "coordinate_system": "normalized_content_text_unicode_characters"},
                "source_family": chunk["source_family"],
                "source_id": chunk.get("source_id"),
                "split": chunk["split"],
                "pattern_id": s["pattern_id"],
                "qa_class": "evidence",
                "counts_as_r3": False,
                "review_basis": payload["review_basis"],
                "human_review_performed": False,
                "three_filter_verdicts": verdict["verdicts"],
                "protocol_version": "auto-agri-release-v2",
            }
            seal(base_row)
            qid = f"auto-eq-{base_row['sample_id'][:24]}"
            if chunk["split"] == "train":
                evidence_out.write(base_row)
                messages_out.write({"messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": s["question"]},
                    {"role": "assistant", "content": s["answer"]},
                ], "sample_id": item.item_id, "qa_class": "evidence"})
                e_stats["accepted_train"] += 1
            elif chunk["split"] == "dev":
                dev_out.write({"messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": s["question"]},
                    {"role": "assistant", "content": s["answer"]},
                ], "sample_id": item.item_id, "qa_class": "evidence"})
                e_stats["accepted_dev"] += 1
            else:
                queries_out.write({
                    "query_id": qid,
                    "question": s["question"], "answerable": True,
                    "split": "test",
                    "qa_class": "evidence",
                    "origin": "rule_extractive_from_test_chunk",
                    "schema_version": "auto-agri-retrieval-queries-v2",
                })
                qrels_out.write({
                    "query_id": qid,
                    "chunk_id": chunk["chunk_id"], "relevance": 2,
                    "basis": "exact_span_checked_auto",
                    "schema_version": "auto-agri-retrieval-qrels-v2",
                })
                e_stats["accepted_test_evalpool"] += 1
        if len(chunk_text_cache) > 4096:
            chunk_text_cache.clear()

    stats = {}
    stats["training/ordinary_qa_train.jsonl"] = ordinary_out.close()
    stats["training/evidence_qa_train.jsonl"] = evidence_out.close()
    stats["training/messages_train.jsonl"] = messages_out.close()
    stats["training/messages_dev.jsonl"] = dev_out.close()
    stats["evaluation/queries.jsonl"] = queries_out.close()
    stats["evaluation/qrels.jsonl"] = qrels_out.close()
    dedupe.close()
    state_db.close()
    elig.close()

    return {
        "schema_version": "auto-agri-qa-stage-v2",
        "ordinary": {
            "seen": o_stats["seen"],
            "accepted_train": o_stats["accepted"],
            "blocked_benchmark": o_stats["blocked_benchmark"],
            "blocked_rights_or_quality": o_stats["blocked_rights_or_quality"],
            "blocked_duplicate_question": o_stats["blocked_duplicate_question"],
            "blocked_eval_leak": o_stats["blocked_eval_leak"],
            "held_out_non_train": o_stats["held_out_non_train"],
        },
        "evidence": {
            "generated": e_stats["generated"],
            "skipped_non_cjk": e_stats["skipped_non_cjk"],
            "accepted_train": e_stats["accepted_train"],
            "accepted_dev": e_stats["accepted_dev"],
            "accepted_test_evalpool": e_stats["accepted_test_evalpool"],
            "blocked_parent_span": e_stats["blocked_parent_span"],
            "blocked_three_filters": e_stats["blocked_three_filters"],
            "filter_reject_codes": dict(filter_rejects),
        },
        "patterns_version": PATTERNS_VERSION,
        "files": stats,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
    }


def _mostly_cjk(text: str) -> bool:
    if not text:
        return False
    head = text[:400]
    cjk = sum(1 for ch in head if "一" <= ch <= "鿿")
    return cjk >= max(8, int(len(head) * 0.15))
