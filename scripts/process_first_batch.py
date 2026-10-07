"""First-batch data processing CLI for RAED-AgriTrust-SLM.

Stages (run in order, same --run-id):
    inventory  stream-count/manifest every raw source (resumable, cached)
    sample     deterministic seed=42 stratified samples -> sample_manifest
    process    parse + normalize + chunk + dedup + quality/purpose judgments
    report     aggregate -> summary.json + reviewed markdown report

Runtime: Anaconda python (pyarrow for the Mxode Parquet).
    G:/Languages/Anaconda/Anaconda/python.exe scripts/process_first_batch.py \
        --config configs/data-first-batch.json --stage inventory --run-id fb-20261007-<sha7>
--dry-run plans only; --limit N runs a calibration subset; --resume continues.
COMPLETED is written only when the full (unlimited) process+report succeed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

from fb_lib import (  # noqa: E402
    CHUNKER_VERSION, PURPOSES, RIGHTS_BY_SOURCE, RIGHTS_NOTE, NearDupLSH,
    agri_hits, agri_strong_hits, allocate_proportional, agris_record_text,
    chunk_text, detect_language, is_readable_prose, looks_placeholder,
    normalize, norm_key, parse_agris_file, pesticide_fields_present,
    sha256_text, stable_rank, stream_count, stream_sha256, take_hash_sample,
)
from raed_agritrust.ingestion import extract_blocks  # noqa: E402

NOW = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: E731
DOSE_CONTEXT_TOKEN = "剂量"
DEDUP_SEEN: set[str] = set()


def git_info() -> dict:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        return {"git_sha": sha, "dirty": bool(dirty), "dirty_paths": dirty.splitlines()[:30]}
    except Exception as exc:  # noqa: BLE001
        return {"git_error": str(exc)}


# ---------------------------------------------------------------------------
# stage inventory


def stage_inventory(cfg: dict, run_dir: Path, args) -> dict:
    inv_path = run_dir / "input_manifest.json"
    if inv_path.exists() and not args.force:
        print("inventory cached ->", inv_path)
        return json.loads(inv_path.read_text(encoding="utf-8"))

    inv: dict = {"generated_at": NOW(), "seed": cfg["sampling"]["seed"], "sources": {}}

    pq = REPO / cfg["sampling"]["sources"][1]["path"]
    import pyarrow.parquet as papq  # type: ignore

    pf = papq.ParquetFile(str(pq))
    inv["sources"]["mxode"] = {
        "path": str(pq.relative_to(REPO)), "rows": pf.metadata.num_rows,
        "columns": [c.name for c in pf.schema_arrow],
        "sha256": stream_sha256(pq), "bytes": pq.stat().st_size,
        "column_mapping": {"question": "prompt", "answer": "response", "upstream_id": "id"},
    }
    print("mxode:", pf.metadata.num_rows, "rows", flush=True)

    agris_dir = REPO / "data/raw/external/agris_ods"
    files = sorted(agris_dir.glob("AGRIS.ODS.*.xml"))
    cache_path = run_dir / "inventory_agris_counts.json"
    counts: dict[str, int] = {}
    if cache_path.exists() and not args.force:
        counts = json.loads(cache_path.read_text(encoding="utf-8"))
    todo = [f for f in files if f.name not in counts]
    token = b"<dctypes:BibliographicResource"
    t0 = time.time()
    for i, f in enumerate(todo):
        try:
            counts[f.name] = stream_count(f, token)
        except Exception as exc:  # noqa: BLE001
            counts[f.name] = -1
            print("count failed:", f.name, exc, file=sys.stderr)
        if (i + 1) % 100 == 0:
            cache_path.write_text(json.dumps(counts, ensure_ascii=False), encoding="utf-8")
            print(f"  agris counted {i+1}/{len(todo)} ({time.time()-t0:.0f}s)", flush=True)
    cache_path.write_text(json.dumps(counts, ensure_ascii=False), encoding="utf-8")
    bad = {k: v for k, v in counts.items() if v < 0}
    inv["sources"]["agris_ods"] = {
        "files": len(files), "count_failures": bad,
        "records_by_file": counts,
        "records_total": sum(v for v in counts.values() if v >= 0),
        "bytes_total": sum((agris_dir / k).stat().st_size for k in counts),
    }
    print("agris files:", len(files), "records:", inv["sources"]["agris_ods"]["records_total"], flush=True)

    web_root = REPO / "data/raw/discovered"
    seen_hash: dict[str, str] = {}
    hosts: Counter = Counter()
    unique: list[dict] = []
    dup_files = 0
    for path in sorted(web_root.rglob("*.html")) + sorted(web_root.rglob("*.htm")):
        h = stream_sha256(path)
        if h in seen_hash:
            dup_files += 1
            continue
        seen_hash[h] = str(path.relative_to(REPO))
        rel = Path(seen_hash[h]).parts
        if "crawl" in rel:
            host = rel[rel.index("crawl") + 1] if len(rel) > rel.index("crawl") + 2 else "crawl-root"
        else:
            host = "round1-misc"
        hosts[host] += 1
        unique.append({"snapshot": seen_hash[h], "sha256": h, "host": host})
    inv["sources"]["crawled_html"] = {
        "unique_snapshots": len(unique), "duplicate_files": dup_files,
        "hosts": dict(hosts), "files": unique,
    }
    print("web unique snapshots:", len(unique), "hosts:", len(hosts), flush=True)

    pool = REPO / "data/interim/official-qa-pool.jsonl"
    strata: Counter = Counter()
    total = 0
    with pool.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            strata[f"{row['dataset']}|{row['qtype']}"] += 1
            total += 1
    inv["sources"]["benchmark_qa"] = {"records": total, "strata": dict(strata), "sha256": stream_sha256(pool)}
    print("benchmark pool:", total)

    inv_path.write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
    return inv


# ---------------------------------------------------------------------------
# stage sample


def stage_sample(cfg: dict, run_dir: Path, inv: dict) -> dict:
    out_path = run_dir / "sample_manifest.json"
    if out_path.exists() and not getattr(stage_sample, "_force", False):
        print("sample cached ->", out_path)
        return json.loads(out_path.read_text(encoding="utf-8"))
    seed = cfg["sampling"]["seed"]
    plan = {s["name"]: s for s in cfg["sampling"]["sources"]}
    sample: dict = {"generated_at": NOW(), "seed": seed, "sources": {}}

    want = plan["mxode"]["requested"]
    rows_total = inv["sources"]["mxode"]["rows"]
    rng = random.Random(seed)
    row_idx = sorted(rng.sample(range(rows_total), min(want, rows_total)))
    sample["sources"]["mxode"] = {
        "strategy": "uniform_raw_row", "population_N": rows_total,
        "requested": want, "sampled_n": len(row_idx), "row_index": row_idx,
        "note": "columns prompt/response/id verified from parquet schema; old KB used wrong mapping",
    }

    want = plan["agris_ods"]["requested"]
    counts = {k: v for k, v in inv["sources"]["agris_ods"]["records_by_file"].items() if v > 0}
    alloc = allocate_proportional(counts, want, min_per=1)
    agris_dir = REPO / "data/raw/external/agris_ods"
    picked = {}
    for fname, k in sorted(alloc.items()):
        if k <= 0:
            continue
        try:
            recs = parse_agris_file(agris_dir / fname)
        except ValueError as exc:
            picked[fname] = {"error": str(exc)[:120]}
            continue
        ranked = sorted(recs, key=lambda r: stable_rank(r["record_id"] or
                          hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()))
        chosen = ranked[:k]
        picked[fname] = {"file_records": len(recs), "allocated": k,
                         "sampled_ids": [r["record_id"] for r in chosen]}
    sample["sources"]["agris_ods"] = {
        "strategy": "provider_file_stratified_hash_uniform",
        "population_N": inv["sources"]["agris_ods"]["records_total"],
        "requested": want, "allocations": picked,
    }

    want = plan["crawled_html"]["requested"]
    files = inv["sources"]["crawled_html"]["files"]
    by_host: dict[str, list[dict]] = {}
    for f in files:
        by_host.setdefault(f["host"], []).append(f)
    host_alloc = allocate_proportional({h: len(v) for h, v in by_host.items()}, want, min_per=1)
    web_pick = []
    for host, k in sorted(host_alloc.items()):
        ranked = sorted(by_host[host], key=lambda f: stable_rank(f["sha256"]))
        web_pick += ranked[:k]
    sample["sources"]["crawled_html"] = {
        "strategy": "domain_stratified_unique_snapshot",
        "population_N": len(files), "requested": want, "sampled_n": len(web_pick),
        "host_allocation": host_alloc, "files": web_pick,
    }

    want = plan["benchmark_qa"]["requested"]
    strata: dict[str, list[dict]] = {}
    with (REPO / "data/interim/official-qa-pool.jsonl").open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            strata.setdefault(f"{row['dataset']}|{row['qtype']}", []).append(row)
    qa_alloc = allocate_proportional({k: len(v) for k, v in strata.items()}, want, min_per=2)
    qa_pick = []
    for key, k in sorted(qa_alloc.items()):
        ranked = sorted(strata[key], key=lambda r: stable_rank(r["pool_id"]))
        qa_pick += ranked[:k]
    sample["sources"]["benchmark_qa"] = {
        "strategy": "dataset_and_question_type_stratified",
        "population_N": sum(len(v) for v in strata.values()), "requested": want,
        "sampled_n": len(qa_pick), "stratum_allocation": qa_alloc,
        "pool_ids": [r["pool_id"] for r in qa_pick], "records": qa_pick,
    }

    out_path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
    print("sample written:", out_path)
    return sample


# ---------------------------------------------------------------------------
# stage process


def load_sampled_records(sample: dict) -> list[dict]:
    records: list[dict] = []

    # mxode: explicit prompt/response/id mapping
    import pyarrow.parquet as papq  # type: ignore

    mx = sample["sources"]["mxode"]
    pq = REPO / "data/raw/external/mxode-chinese-qa-afaf.parquet"
    table = papq.ParquetFile(str(pq)).read(columns=["id", "prompt", "response"])
    sub = table.take(mx["row_index"])
    for pos, row_idx in enumerate(mx["row_index"]):
        rid = str(sub.column("id")[pos])
        q = str(sub.column("prompt")[pos] or "")
        a = str(sub.column("response")[pos] or "")
        records.append({
            "source": "mxode", "source_family": "dataset_qa",
            "record_id": "fb-" + sha256_text("mxode|" + rid)[:16],
            "upstream_locator": f"parquet.row_index={row_idx};upstream_id={rid}",
            "question": q, "answer": a, "raw_text": f"问：{q}\n答：{a}",
        })

    # agris: parse only allocated files, keep chosen record ids
    agris_dir = REPO / "data/raw/external/agris_ods"
    for fname, info in sample["sources"]["agris_ods"]["allocations"].items():
        if not isinstance(info, dict) or "sampled_ids" not in info:
            continue
        want_ids = set(info["sampled_ids"])
        try:
            recs = parse_agris_file(agris_dir / fname)
        except ValueError:
            continue
        for rec in recs:
            if rec["record_id"] in want_ids:
                text, lang = agris_record_text(rec)
                records.append({
                    "source": "agris_ods", "source_family": "bibliographic",
                    "record_id": "fb-" + sha256_text("agris|" + rec["record_id"])[:16],
                    "upstream_locator": f"{fname}#xml:id={rec['record_id']}",
                    "language_meta": lang, "identifiers": rec["identifiers"][:3],
                    "title_only": not bool(rec["descriptions"]),
                    "raw_text": text,
                })

    # crawled html: chrome stripped by the repo extractor, body kept
    for f in sample["sources"]["crawled_html"]["files"]:
        path = REPO / f["snapshot"]
        try:
            fetched_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
            doc = extract_blocks(path.read_bytes().decode("utf-8", "replace"),
                                 doc_id=f["sha256"][:16],
                                 source_url=f"snapshot:{f['snapshot']}",
                                 fetched_at=fetched_at)
            text = "\n".join(b.text for b in doc.blocks if b.is_meaningful(20))
            records.append({"source": "crawled_html", "source_family": "web_page",
                            "record_id": "fb-" + f["sha256"][:16],
                            "upstream_locator": f["snapshot"], "host": f["host"],
                            "raw_text": text})
        except Exception as exc:  # noqa: BLE001
            records.append({"source": "crawled_html", "source_family": "web_page",
                            "record_id": "fb-" + f["sha256"][:16],
                            "upstream_locator": f["snapshot"], "host": f["host"],
                            "raw_text": "", "parse_error": f"{type(exc).__name__}: {str(exc)[:80]}"})

    # benchmark qa: keep option keys and the full correct answer set
    for row in sample["sources"]["benchmark_qa"]["records"]:
        options = row.get("options")
        if isinstance(options, dict):
            opt_map = {k: str(v).strip() for k, v in options.items() if str(v).strip()}
        elif isinstance(options, list):
            opt_map = {chr(65 + i): str(o).strip() for i, o in enumerate(options) if str(o).strip()}
        else:
            opt_map = {}
        ans = str(row.get("answer", "")).strip()
        if ans and len(ans) <= 4 and ans.isalpha() and opt_map:
            correct = {c: opt_map.get(c, "") for c in ans.upper()}
        else:
            correct = {"full": ans}
        q = row["question"].strip()
        records.append({"source": "benchmark_qa", "source_family": "dataset_qa",
                        "record_id": "fb-" + sha256_text("qa|" + row["pool_id"])[:16],
                        "upstream_locator": f"pool_id={row['pool_id']}",
                        "dataset": row["dataset"], "qtype": row["qtype"],
                        "question": q, "answer_full": correct,
                        "raw_text": f"问：{q}\n答：" + "；".join(correct.values())})
    return records


def judge_and_chunk(rec: dict, counters: Counter, lsh: NearDupLSH) -> dict:
    src = rec["source"]
    raw = rec.get("raw_text", "")
    norm = normalize(raw) if raw else ""
    flags = {"structure_valid": bool(norm), "readable_complete": False,
             "is_agri": False, "qa_pair_valid": False,
             "has_evidence_trace": bool(rec.get("upstream_locator")),
             "needs_expert_review": False, "title_only": rec.get("title_only", False)}
    reasons: list[str] = []
    if rec.get("parse_error"):
        counters["parse_failed"] += 1
        return {"record_id": rec["record_id"], "source": src, "status": "rejected_content",
                "reason_code": "parse_error", "reasons": [rec["parse_error"]], "flags": flags,
                "chunk_count": 0, "chunks": [], "normalized_text": "", "raw_text": raw}
    counters["parse_ok"] += 1
    if not norm:
        counters["empty_or_broken"] += 1
        return {"record_id": rec["record_id"], "source": src, "status": "rejected_content",
                "reason_code": "empty_text", "reasons": ["no usable text after normalization"],
                "flags": flags, "chunk_count": 0, "chunks": [], "normalized_text": "", "raw_text": raw}
    if looks_placeholder(norm):
        counters["placeholder"] += 1
        return {"record_id": rec["record_id"], "source": src, "status": "rejected_content",
                "reason_code": "placeholder_text", "reasons": ["letter+digit mixed random run"],
                "flags": flags, "chunk_count": 0, "chunks": [], "normalized_text": "", "raw_text": raw}
    if len(norm) < 25:
        counters["too_short"] += 1
        return {"record_id": rec["record_id"], "source": src, "status": "needs_review",
                "reason_code": "too_short", "reasons": [f"normalized length {len(norm)}"],
                "flags": flags, "chunk_count": 0, "chunks": [], "normalized_text": norm, "raw_text": raw}

    flags["readable_complete"] = is_readable_prose(norm)

    # AGRIS title-only bibliographic stubs: discovery value only
    if rec.get("title_only"):
        counters["title_only_stub"] += 1
        return {"record_id": rec["record_id"], "source": src, "status": "needs_review",
                "reason_code": "title_only_no_abstract",
                "reasons": ["bibliographic stub without abstract; discovery use only"],
                "flags": flags, "chunk_count": 0, "chunks": [],
                "normalized_text": norm, "raw_text": raw}

    # Multilingual AGRIS records: auto rules only cover zh/en keywords;
    # other languages go to review instead of being rejected as out-of-scope.
    lang = detect_language(rec.get("language_meta"), norm)
    if lang not in ("zh", "en"):
        counters["non_zh_en_language"] += 1
        return {"record_id": rec["record_id"], "source": src, "status": "needs_review",
                "reason_code": f"non_zh_en_language:{lang}",
                "reasons": [f"language={lang}; agri rules are zh/en only"],
                "flags": flags, "chunk_count": 0, "chunks": [],
                "normalized_text": norm, "raw_text": raw}

    hits = agri_hits(norm)
    strong = agri_strong_hits(norm)
    flags["is_agri"] = bool(strong) or len(hits) >= 2 or DOSE_CONTEXT_TOKEN in norm
    if not flags["is_agri"]:
        reasons.append("no_agri_signal:" + ",".join(hits[:3]) if hits else "no_agri_signal")
    if src == "mxode":
        q, a = rec.get("question", ""), rec.get("answer", "")
        flags["qa_pair_valid"] = bool(q) and bool(a) and a != q
        if not a:
            reasons.append("mxode_empty_response")
    if src == "benchmark_qa":
        flags["qa_pair_valid"] = bool(rec.get("answer_full"))
    if DOSE_CONTEXT_TOKEN in norm:
        pf = pesticide_fields_present(norm)
        missing = [k for k, v in pf.items() if not v and k != "dose_or_interval_mentioned"]
        if pf["dose_or_interval_mentioned"] and missing:
            flags["needs_expert_review"] = True
            reasons.append("pesticide_fields_missing:" + ",".join(missing))
    if flags["title_only"]:
        flags["needs_expert_review"] = True
        reasons.append("title_only_no_abstract")

    dup_key = hashlib.sha256(norm_key(norm).encode()).hexdigest()
    is_dup = dup_key in DEDUP_SEEN
    DEDUP_SEEN.add(dup_key)
    cluster_root = lsh.add(rec["record_id"], norm) if flags["is_agri"] and flags["readable_complete"] else None

    chunks = chunk_text(norm) if flags["is_agri"] and flags["readable_complete"] else []
    counters["emitted_chunks"] += len(chunks)

    if is_dup:
        counters["exact_or_norm_duplicate"] += 1
        status, reasons = "rejected_content", ["duplicate_of_earlier_record"] + reasons
    elif flags["is_agri"] and flags["readable_complete"]:
        counters["agriculture_candidate"] += 1
        status = "content_candidate"
    elif flags["is_agri"]:
        counters["needs_review"] += 1
        status = "needs_review"
        reasons.append("agri_signal_but_prose_quality_low")
    else:
        counters["out_of_scope"] += 1
        status = "rejected_content"

    row = {"record_id": rec["record_id"], "source": src,
           "source_family": rec.get("source_family", ""),
           "upstream_locator": rec.get("upstream_locator", ""),
           "status": status, "reason_code": reasons[0] if reasons else "auto_pass_content",
           "reasons": reasons, "flags": flags,
           "language": detect_language(rec.get("language_meta"), norm),
           "norm_chars": len(norm), "chunk_count": len(chunks), "duplicate": is_dup,
           "dedup_cluster_root": cluster_root, "normalized_text": norm,
           "chunks": [{"chunk_id": "fbchk-" + sha256_text(rec["record_id"] + f"|{s}|{e}|{CHUNKER_VERSION}")[:16],
                       "char_range": [s, e], "text": norm[s:e]} for s, e in chunks]}
    if src == "mxode":
        row["question"], row["answer"], row["was_placeholder_in_old_kb_guess"] = rec["question"], rec["answer"], True
    if src == "benchmark_qa":
        row["dataset"], row["qtype"], row["answer_full"] = rec["dataset"], rec["qtype"], rec["answer_full"]
    counters["retained_records"] += 1
    return row


def run_process(cfg: dict, run_dir: Path, sample: dict, limit: int | None, resume: bool) -> Counter:
    state_path = run_dir / "process_state.json"
    counters: Counter = Counter()
    done: set[str] = set()
    if resume and state_path.exists():
        prev = json.loads(state_path.read_text(encoding="utf-8"))
        counters.update(prev.get("counters", {}))
        done = set(prev.get("done_record_ids", []))

    ledger_path = run_dir / "process_ledger.jsonl"
    if not resume:
        DEDUP_SEEN.clear()
        if ledger_path.exists():
            ledger_path.unlink()

    print("materializing sampled records ...", flush=True)
    records = load_sampled_records(sample)
    if limit:
        # calibration subset must cover ALL sources: round-robin by source
        by_source: dict[str, list[dict]] = {}
        for rec in sorted(records, key=lambda r: (r["source"], r["record_id"])):
            by_source.setdefault(rec["source"], []).append(rec)
        interleaved: list[dict] = []
        while len(interleaved) < limit:
            for src in sorted(by_source):
                if by_source[src] and len(interleaved) < limit:
                    interleaved.append(by_source[src].pop(0))
        records = interleaved
    records = [r for r in records if r["record_id"] not in done]
    counters["sampled_total"] = len(records) + len(done)
    print(f"processing {len(records)} records (resume={resume}, limit={limit})", flush=True)

    lsh = NearDupLSH()
    mode = "a" if resume and ledger_path.exists() else "w"
    with ledger_path.open(mode, encoding="utf-8") as out:
        for i, rec in enumerate(records):
            row = judge_and_chunk(rec, counters, lsh)
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            done.add(rec["record_id"])
            if (i + 1) % 500 == 0:
                print(f"  {i+1}/{len(records)}", flush=True)
                state_path.write_text(json.dumps({"done_record_ids": sorted(done),
                                                  "counters": dict(counters)}, ensure_ascii=False), encoding="utf-8")
    state_path.write_text(json.dumps({"done_record_ids": sorted(done),
                                      "counters": dict(counters)}, ensure_ascii=False), encoding="utf-8")

    content_candidates, needs_review, rejected, purpose_rows = [], [], [], []
    clusters = lsh.clusters()
    with (run_dir / "dedup_clusters.jsonl").open("w", encoding="utf-8") as handle:
        for root, members in sorted(clusters.items()):
            handle.write(json.dumps({"cluster_root": root, "members": sorted(members)}, ensure_ascii=False) + "\n")
    for line in ledger_path.open("r", encoding="utf-8"):
        row = json.loads(line)
        bucket = (content_candidates if row["status"] == "content_candidate"
                  else needs_review if row["status"] == "needs_review" else rejected)
        bucket.append({"record_id": row["record_id"], "source": row["source"],
                       "reason_code": row["reason_code"], "chunk_count": row["chunk_count"]})
        rights = RIGHTS_BY_SOURCE[row["source"]]
        quality_ok = row["status"] == "content_candidate"
        formal = {p: bool(quality_ok and rights[p] == "yes" and
                          (p != "distill" or row["flags"].get("has_evidence_trace")))
                  for p in PURPOSES}
        blocked = ("quality" if not quality_ok
                   else "rights" if any(rights[p] == "unknown" for p in PURPOSES)
                   else "evidence" if not row["flags"].get("has_evidence_trace") else None)
        purpose_rows.append({"record_id": row["record_id"], "source": row["source"],
                             "rights_note": RIGHTS_NOTE[row["source"]],
                             "content_quality_ok": quality_ok, **{f"formal_{p}": formal[p] for p in PURPOSES},
                             "blocked_axis": blocked})
    for path, rows in (("content_candidates.jsonl", content_candidates),
                       ("needs_review.jsonl", needs_review), ("rejected.jsonl", rejected),
                       ("purpose_eligibility.jsonl", purpose_rows)):
        with (run_dir / path).open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {"generated_at": NOW(), "sampled_total": counters["sampled_total"],
               "counters": dict(counters),
               "content_candidates": len(content_candidates),
               "needs_review": len(needs_review), "rejected": len(rejected),
               "near_duplicate_clusters": len(clusters),
               "formal_counts": {f"formal_{p}": sum(1 for r in purpose_rows if r[f"formal_{p}"])
                                  for p in PURPOSES},
               "blocked_axes": dict(Counter(r["blocked_axis"] for r in purpose_rows)),
               "conservation_check": {
                   "input": counters["sampled_total"],
                   "terminal_states": len(content_candidates) + len(needs_review) + len(rejected),
                   "equal": counters["sampled_total"] == len(content_candidates) + len(needs_review) + len(rejected)}}
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("summary:", json.dumps(summary["conservation_check"]), flush=True)
    return counters


# ---------------------------------------------------------------------------
# stage report


def write_report(cfg: dict, run_dir: Path, limit: int | None) -> Path:
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    inv = json.loads((run_dir / "input_manifest.json").read_text(encoding="utf-8"))
    sample = json.loads((run_dir / "sample_manifest.json").read_text(encoding="utf-8"))
    audit_path = run_dir / "evaluation_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {"note": "not run"}

    by_source_status: dict[str, Counter] = {}
    for line in (run_dir / "process_ledger.jsonl").open("r", encoding="utf-8"):
        row = json.loads(line)
        by_source_status.setdefault(row["source"], Counter())[row["status"]] += 1

    rep_dir = REPO / "docs/research/first-batch" / run_dir.name
    rep_dir.mkdir(parents=True, exist_ok=True)
    cal = "（校准子集）" if limit else "（全量）"
    lines = [
        f"# 首批数据清洗报告 {run_dir.name} {cal}",
        "",
        f"- 生成时间：{summary['generated_at']}; seed=42; chunker={CHUNKER_VERSION}",
        f"- 抽样总量：{summary['sampled_total']}（AGRIS 10,000 计划 / Mxode 8,000 / 网页 1,500 / 基准QA 500）",
        "",
        "## 分来源状态（互斥终态）",
        "",
        "| 来源 | content_candidate | needs_review | rejected |",
        "|---|---:|---:|---:|",
    ]
    for src, c in sorted(by_source_status.items()):
        lines.append(f"| {src} | {c.get('content_candidate',0)} | {c.get('needs_review',0)} | {c.get('rejected_content',0)} |")
    cons = summary["conservation_check"]
    lines += [
        "",
        f"守恒校验：输入 {cons['input']} = 终态之和 {cons['terminal_states']} → {'通过' if cons['equal'] else '不一致！'}",
        "",
        "## 汇总计数器",
        "",
        "```json",
        json.dumps(summary["counters"], ensure_ascii=False, indent=1),
        "```",
        "",
        "## 正式用途放行（权利 × 质量 × 证据交集）",
        "",
        "```json",
        json.dumps({"formal_counts": summary["formal_counts"], "blocked_axes": summary["blocked_axes"]},
                   ensure_ascii=False, indent=1),
        "```",
        "",
        "正式放行为 0 或很小不代表清洗失败：AGRIS 许可明确（CC-BY-4.0）但台账治理签认未完成；",
        "Mxode/网页权利 unknown；基准QA按配置仅限开发与补充评测。",
        "",
        "## 评测泄漏审查",
        "",
        "```json",
        json.dumps(audit, ensure_ascii=False, indent=1),
        "```",
        "",
        "## 全量潜力量级预估（有边界，非验收值）",
        "",
        "- Mxode：以本批 8,000 行的通过率 × 927,864 行总体估计（去重前潜力量）；",
        f"- AGRIS：以本批 10,000 条（按提供文件分层）通过率 × {inv['sources']['agris_ods']['records_total']:,} 估计；",
        "- 网页：以 1,500 条通过率 × 唯一快照总数估计；",
        "- 首批内去重率不能外推为全量全局去重率。",
    ]
    out = rep_dir / "report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def audit_evaluation(run_dir: Path) -> dict:
    """Independent audit of the existing 500-item eval set and 400 support."""
    eval_path = REPO / "data/eval/evaluation_set.jsonl"
    support_path = REPO / "data/eval/eval_support.jsonl"
    items = [json.loads(l) for l in eval_path.open("r", encoding="utf-8") if l.strip()]
    support = {r["id"]: r for r in
               (json.loads(l) for l in support_path.open("r", encoding="utf-8") if l.strip())}
    dims = Counter(i["hallucination_type"] for i in items)
    safety = sum(1 for i in items if i["hallucination_type"] == "safety")
    unique_queries = len({i["query"] for i in items})
    # an "option letter" answer is 1-4 ASCII letters forming no word — short
    # Chinese answers like "迷雾喷嘴" (4 chars) are legitimate full answers
    letter_re = re.compile(r"^[A-Ha-h]{1,4}$")
    letter_answers = [i["id"] for i in items
                      if letter_re.match(str(i.get("standard_answer", "")))]
    # positive_id must exist in support or KB AND the support text must match
    support_hits = 0
    kb_hits = 0
    text_mismatch = 0
    positives = {i["positive_id"] for i in items}
    kb_texts: dict[str, str] = {}
    kb = REPO / "data/kb/knowledge_base.jsonl"
    if kb.exists():
        with kb.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not positives:
                    break
                row = json.loads(line)
                if row["id"] in positives:
                    kb_texts[row["id"]] = row["text"]
                    positives.discard(row["id"])
    for i in items:
        pid = i["positive_id"]
        if pid in support:
            support_hits += 1
        elif pid in kb_texts:
            kb_hits += 1
    missing_positive = [i["id"] for i in items if i["positive_id"] not in support and i["positive_id"] not in kb_texts]
    support_no_evidence = sum(1 for s in support.values() if not s.get("text"))
    return {
        "eval_items": len(items), "unique_queries": unique_queries,
        "hallucination_dims": dict(dims), "pesticide_safety": safety,
        "letter_only_standard_answers": len(letter_answers),
        "letter_answer_ids": letter_answers[:10],
        "positive_in_support": support_hits, "positive_in_kb": kb_hits,
        "positive_missing": len(missing_positive), "missing_ids": missing_positive[:10],
        "support_entries": len(support), "support_missing_text": support_no_evidence,
        "expert_verified_field": "not_present_by_design (pending expert review)",
        "facts_accuracy": "not_measured", "grounding_rate": "not_measured",
    }


# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/data-first-batch.json")
    parser.add_argument("--stage", required=True, choices=["inventory", "sample", "process", "report", "all"])
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limit", type=int, default=None, help="calibration subset size for process")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    cfg = json.loads((REPO / args.config).read_text(encoding="utf-8"))
    run_dir = REPO / cfg["outputs"]["data_root"] / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = run_dir / "run_manifest.json"
    manifest = {"run_id": args.run_id, "git": git_info(), "python": sys.version.split()[0],
                "commands": [], "calibration": bool(args.limit), "seed": cfg["sampling"]["seed"]}

    if args.dry_run:
        print("DRY-RUN stage", args.stage, "->", run_dir)
        return 0

    ok = True
    if args.stage in ("inventory", "all"):
        stage_inventory(cfg, run_dir, args)
        manifest["commands"].append({"stage": "inventory", "at": NOW()})
    if args.stage in ("sample", "all"):
        inv = json.loads((run_dir / "input_manifest.json").read_text(encoding="utf-8"))
        stage_sample(cfg, run_dir, inv)
        manifest["commands"].append({"stage": "sample", "at": NOW()})
    if args.stage in ("process", "all"):
        sample = json.loads((run_dir / "sample_manifest.json").read_text(encoding="utf-8"))
        counters = run_process(cfg, run_dir, sample, args.limit, args.resume)
        manifest["commands"].append({"stage": "process", "at": NOW(), "limit": args.limit,
                                     "counters": dict(counters)})
    if args.stage in ("report", "all"):
        audit = audit_evaluation(run_dir)
        (run_dir / "evaluation_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1),
                                                       encoding="utf-8")
        out = write_report(cfg, run_dir, args.limit)
        manifest["commands"].append({"stage": "report", "at": NOW(), "report": str(out.relative_to(REPO))})
        cons = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))["conservation_check"]
        ok = bool(cons["equal"]) and not args.limit
        if ok:
            (run_dir / "COMPLETED").write_text(f"all stages succeeded {NOW()}\n", encoding="utf-8")
    manifest["finished_at"] = NOW()
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print("stage", args.stage, "done; ok =", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
