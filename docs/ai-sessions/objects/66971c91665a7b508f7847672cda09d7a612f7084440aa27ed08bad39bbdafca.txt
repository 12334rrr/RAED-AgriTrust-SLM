"""Offline stages with input-bound transactional checkpoints."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from . import CHUNKER_VERSION, NORMALIZER_VERSION, PARSER_VERSION, PIPELINE_VERSION, QUALITY_VERSION
from .adapters import (benchmark_content, html_content, iter_source, mxode_qa, work_keys)
from .contract import SCHEMA_VERSION, digest, dumps, normalize, norm_key, seal, text_hash, validate_chunk
from .inventory import atomic_json, code_state, inventory, load_web_links, now, runtime, verify_inputs
from .quality import QualityRules, chunk_ranges
from .rights import Registry, purpose_decision
from .store import Store

STAGES = ("inventory", "normalize", "dedup", "split", "chunk", "validate", "export", "report")


def check_config(cfg: dict):
    if cfg["record_contract"] != SCHEMA_VERSION or any(cfg["network"].values()):
        raise ValueError("this CPU pipeline requires unified-agri-v1 and all network/teacher switches disabled")
    if cfg["normalization"]["truncate_long_text"]:
        raise ValueError("truncation is forbidden")
    if cfg["dedup"]["hash"] != "sha256_full_digest" or not cfg["dedup"]["global_exact"]:
        raise ValueError("global SHA256 dedup is required")
    if sum(cfg["split"]["planned_ratios"].values()) != 1:
        raise ValueError("split ratios must sum to 1")
    if cfg["chunking"]["tokenizer_revision"] is not None:
        raise ValueError("character chunker cannot claim model-token lengths")
    if not (0 <= cfg["chunking"]["overlap_sentences"] <= 2):
        raise ValueError("unsupported sentence overlap")
    if not 0 < cfg["chunking"]["target_chars"] <= cfg["chunking"]["soft_max_chars"]:
        raise ValueError("invalid character chunk limits")
    if cfg["execution"]["parquet_batch_rows"] <= 0 or cfg["execution"]["checkpoint_rows"] <= 0:
        raise ValueError("positive batch sizes required")


def paths_for(root: Path, cfg: dict, run_id: str):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{1,100}", run_id):
        raise ValueError("unsafe run_id")
    return {k: root / cfg["outputs"][v] / run_id for k, v in
            (("interim", "interim_root"), ("processed", "processed_root"),
             ("quarantine", "quarantine_root"), ("report", "reviewed_report_root"))}


def peak_memory_mib() -> float:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                "PagefileUsage", "PeakPagefileUsage")]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = kernel.GetCurrentProcess()
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(c), c.cb):
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo failed")
        return c.PeakWorkingSetSize / 2**20
    import resource
    # Darwin reports bytes; Linux and the other supported POSIX hosts use KiB.
    scale = 2**20 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale


def check_resources(root: Path, cfg: dict):
    if shutil.disk_usage(root).free < cfg["execution"]["min_free_disk_gib"] * 2**30:
        raise ValueError("free disk below configured limit; checkpoint retained")
    peak = peak_memory_mib()
    if peak > cfg["execution"]["max_process_memory_mib"]:
        raise ValueError("process peak memory exceeds configured limit; checkpoint retained")


def canonical(root: Path, entry: dict, pos: int, raw: dict | list, upstream: str, cfg: dict,
              registry: Registry, rules: QualityRules, store_ref: str, converter=None):
    adapter, dataset = entry["adapter"], entry["dataset"]
    source_ids = []
    if adapter in ('wikimedia_xml', 'jats_xml'):
        content, meta, kind, original = converter(raw)
    elif adapter == "agris":
        content, meta, kind, original = converter(raw)
        if kind == "metadata" and not content["title"] and not meta["identifiers"]:
            meta["identifiers"] = ["xml:id=" + upstream] if upstream else []
    elif adapter == "mxode":
        q, a, upstream = mxode_qa(raw, cfg["inputs"]["mxode_columns"])
        if not q.strip() or not a.strip():
            raise ValueError("empty Mxode question/response")
        original = "问：" + q + "\n答：" + a
        content = {"title": "", "text": normalize(original), "question": normalize(q), "answer": normalize(a),
                   "options": {}, "correct_options": []}
        meta, kind = {"language": None, "evidence_class": "unverified_qa"}, "qa"
    elif adapter == "html":
        matches = [r for r in raw if r.get("sha256") == entry["sha256"] and r.get("url")]
        urls = sorted(set(r["url"] for r in matches))
        url = urls[0] if len(urls) == 1 else None
        for r in matches:
            source_ids.extend(r.get("source_ids", []) or ([r["source_id"]] if r.get("source_id") else []))
        fetched_at = min((r["ts"] for r in matches if r.get("ts")), default=None)
        from urllib.parse import urlsplit
        profile = cfg["inputs"].get("html_profiles", {}).get(urlsplit(url).hostname) if url else None
        if cfg["inputs"].get("html_profiles") and not url:
            raise ValueError("profile_requires_hash_bound_canonical_url")
        content, meta, kind, original = html_content(root / entry["path"], url, fetched_at, profile=profile)
        meta["canonical_url_candidates"] = urls
        if not url:
            meta["trace_status"] = "trace_pending"
    else:
        if not isinstance(raw, dict):
            raise ValueError("QA row must be object")
        if raw.get("__parse_error__"):
            raise ValueError(raw["__parse_error__"])
        content, meta, kind, original = benchmark_content(raw, dataset)
    if kind == "document" and not content["text"].strip():
        raise ValueError("empty_document_text")
    if not source_ids and entry.get("source_url"):
        sid = registry.source_for_url(entry["source_url"])
        source_ids = [sid] if sid else []
    rights = registry.decisions(source_ids)
    meta.update({"dataset": dataset, "revision": entry["revision"] if entry["revision"] != "local_snapshot" else entry["sha256"],
                 "original_split": entry.get("original_split", "unknown"), "upstream_id": upstream or None,
                 "crop": meta.get("crop", []), "region": meta.get("region", []), "growth_stage": meta.get("growth_stage", []),
                 "missing_fields": [k for k in ("crop", "region", "growth_stage", "validity", "factual_review") if not meta.get(k)],
                 "benchmark_or_eval_origin": bool(meta.get("benchmark_or_eval_origin", False))})
    namespace = dataset if adapter in ("agris", "mxode", "html", "wikimedia_xml", "jats_xml") else dataset + ":" + meta["revision"] + ":" + meta["original_split"]
    aliases = [digest(k) for k in work_keys(content, meta, upstream, namespace)]
    family = min(aliases)
    origin = [dataset, meta["revision"], meta["original_split"], upstream or digest(raw)]
    doc_id = digest([namespace, meta.get("canonical_url") or upstream or family])
    locator = {"type": adapter, "path": entry["path"], "upstream_id": upstream or None, "position": pos,
               "dataset": dataset, "revision": meta["revision"], "original_split": meta["original_split"]}
    if adapter == 'wikimedia_xml':
        locator['coordinate_system'] = 'page_id_revision_id_and_revision_wikitext_unicode'
        locator['page_id'] = meta['page_id']
        locator['revision_id'] = meta['revision_id']
    elif adapter == "agris":
        locator["xml_fields"] = ["dc:title", "dc:description", "xml:lang"]
        locator["coordinate_system"] = "BibliographicResource_ordinal_zero_based"
    else:
        locator["coordinate_system"] = "source_row_zero_based" if adapter != "html" else "html_snapshot"
    raw_hash = text_hash(original)
    quality = rules.judge(content, meta, kind)
    if quality["rule_signals"]["high_risk"]:
        fields = ("registration_or_label_ref", "effective_date", "expiry_date", "region", "crop", "target",
                  "formulation", "concentration", "dose", "dose_unit", "application_method", "safety_interval", "contraindications")
        meta["pesticide_fields"] = {k: None for k in fields}
        meta["pesticide_fields"]["review_status"] = "pending_effective_label_and_expert"
        meta["pesticide_fields"]["missing_fields"] = list(fields)
    meta["language"] = quality["rule_signals"]["language"]
    row = {"schema_version": SCHEMA_VERSION, "record_id": digest([origin, content, raw_hash]), "record_type": kind,
           "source_id": source_ids[0] if len(set(source_ids)) == 1 else None, "source_family": family,
           "doc_id": doc_id, "snapshot_id": digest([entry["path"], entry["sha256"]]),
           "source_hash": entry["sha256"], "upstream_locator": locator,
           "original_text_ref": "sqlite:" + store_ref + "#originals/" + raw_hash, "original_text_hash": raw_hash,
           "content": content, "metadata": meta, "quality": quality, "rights": rights,
           "evidence": {"status": "traceable" if meta.get("trace_status") != "trace_pending" else "absent",
                        "references": [locator], "claims": [], "review_refs": [], "grounding_rate": "not_measured"},
           "dedup": {"exact_group": digest([kind, {k: norm_key(v) if isinstance(v, str) else v for k, v in content.items()},
                                            {k: meta.get(k) for k in ("identifiers", "dates", "creators")} if kind == "metadata" else None]),
                     "near_group": None, "representative": None, "source_links_ref": "sqlite:" + store_ref + "#links",
                     "work_aliases": aliases},
           "split": "unassigned", "split_group_id": None,
           "pipeline": {"parser": PARSER_VERSION, "normalizer": NORMALIZER_VERSION, "quality": QUALITY_VERSION,
                        "config_hash": rules.config_hash}}
    return row, original


def normalize_stage(root, cfg, manifest, store, locations, *, limit=None, sample=None):
    registry = Registry(root, [e["path"] for e in manifest["files"] if e["role"] == "source_ledger"])
    web_links, rules = load_web_links(root, manifest), QualityRules(cfg["quality_rules"])
    rules.config_hash = digest(cfg)
    store_ref = (locations["quarantine"] / "state.sqlite").relative_to(root).as_posix()
    counts = Counter()
    selected = sample_selector(sample) if sample else None
    processed = 0
    for entry in manifest["files"]:
        if entry["role"] != "primary":
            continue
        if selected and not selected.file_allowed(entry):
            continue
        path = entry["path"]
        cursor = store.db.execute("SELECT next_position,complete FROM progress WHERE path=?", (path,)).fetchone()
        if cursor and cursor[1]:
            continue
        position = cursor[0] if cursor else 0
        n, last = 0, position
        try:
            xml_ids = selected.xml.get(Path(path).name) if selected and entry["adapter"] == "agris" else None
            for pos, raw, upstream, converter in iter_source(root, entry, cfg, web_links, xml_ids):
                if selected and not selected.accept(entry, pos, raw, upstream):
                    last = pos + 1
                    continue
                if pos < position:
                    continue
                if limit is not None and processed >= limit:
                    store.db.execute("INSERT OR REPLACE INTO progress VALUES(?,?,0)", (path, last))
                    store.db.commit()
                    return False
                locator_key = digest([path, entry["sha256"], pos])
                link = {"locator_key": locator_key, "path": path, "position": pos, "source_hash": entry["sha256"],
                        "source": entry["dataset"], "upstream_id": upstream}
                try:
                    row, original = canonical(root, entry, pos, raw, upstream, cfg, registry, rules, store_ref, converter)
                    terminal = store.insert(row, original, entry["dataset"], link)
                except (ValueError, TypeError, KeyError) as exc:
                    if "collision" in str(exc):
                        raise
                    terminal = "rejected_content" if str(exc) in ("empty_document_text", "empty Mxode question/response") else "parse_failed"
                    raw_failure_hash = __import__("hashlib").sha256(json.dumps(raw,ensure_ascii=True,sort_keys=True,default=str).encode("utf-8")).hexdigest()
                    link.update(terminal_state=terminal, reason_codes=[str(exc)[:180]], raw_record_hash=raw_failure_hash)
                    store.db.execute("INSERT INTO links VALUES(?,NULL,?,?,?)", (locator_key, entry["dataset"], terminal, dumps(link)))
                counts[terminal] += 1
                n, processed, last = n + 1, processed + 1, pos + 1
                if n % cfg["execution"]["checkpoint_rows"] == 0:
                    store.db.execute("INSERT OR REPLACE INTO progress VALUES(?,?,0)", (path, last))
                    store.db.commit()
                    check_resources(root, cfg)
                    if processed % 20000 == 0:
                        print(f"normalize committed={processed} source={entry['dataset']} states={dict(counts)}", flush=True)
            store.db.execute("INSERT OR REPLACE INTO progress VALUES(?,?,1)", (path, last))
            store.db.commit()
        except (OSError, ValueError, __import__("xml.etree.ElementTree", fromlist=["ParseError"]).ParseError) as exc:
            store.db.rollback()
            raise ValueError(f"file stage failed, committed prefix retained: {path}: {exc}") from exc
    store.set("normalize_done", True)
    store.db.commit()
    return True


class sample_selector:
    """Frozen first-batch membership reconstructed against raw sources."""
    def __init__(self, sample):
        self.sample = sample["sources"]
        self.mx = set(self.sample["mxode"]["row_index"])
        self.web = {f["snapshot"].replace("\\", "/") for f in self.sample["crawled_html"]["files"]}
        self.xml = {k: set(v.get("sampled_ids", [])) for k, v in self.sample["agris_ods"]["allocations"].items()}
        self.qa = Counter((r["dataset"], r["origin_file"], r["question"], str(r["answer"]))
                          for r in self.sample["benchmark_qa"]["records"])

    def file_allowed(self, e):
        return e["adapter"] == "mxode" or (e["adapter"] == "agris" and Path(e["path"]).name in self.xml) or (
            e["adapter"] == "html" and e["path"] in self.web) or e["dataset"] in ("AgriEval", "CROP", "LIVED")

    def accept(self, e, pos, raw, upstream):
        if e["adapter"] == "mxode":
            return pos in self.mx
        if e["adapter"] == "agris":
            return upstream in self.xml.get(Path(e["path"]).name, set())
        if e["adapter"] == "html":
            return e["path"] in self.web
        q = raw.get("question", raw.get("Question", ""))
        a = raw.get("answer", raw.get("Answer", raw.get("answers", "")))
        if isinstance(a, list):
            a = " ".join(str(v) for v in a)
        key = (e["dataset"], Path(e["path"]).name, q.strip(), str(a).strip())
        # Membership, rather than decrementing runtime counters, survives resume.
        if self.qa[key] > 0:
            self.qa[key] -= 1
            return True
        return False


def protected(text):
    return (tuple(re.findall(r"[-+]?\d+(?:\.\d+)?\s*(?:%|[a-zA-Z²³/]+)?", text)),
            tuple(re.findall(r"不得|不能|禁止|不应|禁用|\b(?:not|never|without|must|only)\b", text, re.I)))


def near_anchors(text, cfg):
    key = norm_key(text)
    width = cfg["near_anchor_chars"]
    n = cfg["near_sketch_windows"]
    anchors = sorted({text_hash(key[round(i * max(0, len(key) - width) / max(1, n - 1)):
                                   round(i * max(0, len(key) - width) / max(1, n - 1)) + width]) for i in range(n)})
    return anchors[:cfg["near_bands"]]


def dedup_stage(root, cfg, store):
    if not store.get("normalize_done"):
        raise ValueError("normalize incomplete")
    store.db.execute("CREATE TABLE IF NOT EXISTS passages(hash TEXT PRIMARY KEY,family TEXT)")
    store.db.execute("CREATE INDEX IF NOT EXISTS records_exact ON records(exact_key)")
    store.db.execute("CREATE INDEX IF NOT EXISTS records_family ON records(family)")
    store.db.execute("CREATE TABLE IF NOT EXISTS question_variants(question_hash TEXT,options_hash TEXT,answers_hash TEXT,rid TEXT,PRIMARY KEY(question_hash,rid))")
    store.db.execute("CREATE INDEX IF NOT EXISTS relations_right ON relations(right_id)")
    cursor = store.get("dedup_cursor") or 0
    metrics = Counter(store.get("near_metrics") or {})
    query = """SELECT r.rowid,r.rid,r.family,r.state,r.payload FROM records r
               JOIN exact_groups e ON e.representative=r.rid WHERE r.rowid>? ORDER BY r.rowid"""
    for rowid, rid, family, state, payload in store.db.execute(query, (cursor,)):
        record = Store.unpack(payload)
        text = record["content"]["text"]
        if record["record_type"] == "qa" and record["content"]["correct_options"]:
            question_hash = text_hash(norm_key(record["content"]["question"]))
            options_hash = digest(record["content"]["options"])
            answers_hash = digest(sorted(record["content"]["correct_options"]))
            for other, in store.db.execute("SELECT rid FROM question_variants WHERE question_hash=? AND options_hash=? AND answers_hash!=?", (question_hash, options_hash, answers_hash)):
                store.db.execute("INSERT OR IGNORE INTO relations VALUES(?,?,?,?)", (min(rid,other),max(rid,other),"benchmark_gold_disagreement","pending_review"))
            store.db.execute("INSERT OR IGNORE INTO question_variants VALUES(?,?,?,?)", (question_hash,options_hash,answers_hash,rid))
        if state in ("content_candidate", "needs_review") and record["record_type"] != "metadata":
            metrics["sketched_records"] += 1
            anchors = near_anchors(text, cfg["dedup"])
            candidates = set()
            for anchor in anchors:
                hits = store.db.execute("SELECT rid FROM near_keys WHERE key=? ORDER BY rid LIMIT ?", (
                    anchor, cfg["dedup"]["near_max_candidates"] + 1)).fetchall()
                if len(hits) > cfg["dedup"]["near_max_candidates"]:
                    metrics["overflow_buckets"] += 1
                candidates.update(r[0] for r in hits[:cfg["dedup"]["near_max_candidates"]])
            for other in sorted(candidates):
                twin = store.record(other)
                other_text = twin["content"]["text"]
                if min(len(text), len(other_text)) < max(len(text), len(other_text)) * cfg["dedup"]["near_length_ratio_min"]:
                    continue
                if protected(text) != protected(other_text):
                    metrics["protected_condition_mismatch"] += 1
                    continue
                if max(len(text), len(other_text)) > 20000:
                    metrics["oversize_pair_pending"] += 1
                    continue
                metrics["verified_pairs"] += 1
                matcher = SequenceMatcher(None, norm_key(text), norm_key(other_text), autojunk=True)
                if matcher.quick_ratio() < cfg["dedup"]["near_similarity_min"]:
                    continue
                score = matcher.ratio()
                if score >= cfg["dedup"]["near_similarity_min"]:
                    store.union(family, twin["source_family"])
                    store.db.execute("INSERT OR IGNORE INTO relations VALUES(?,?,?,?)", (
                        min(rid, other), max(rid, other), "near_duplicate_preserved", str(round(score, 8))))
                    metrics["near_links"] += 1
            store.db.executemany("INSERT OR IGNORE INTO near_keys VALUES(?,?)", [(a, rid) for a in anchors])
        if state == "content_candidate":
            for start, end in chunk_ranges(text, cfg["chunking"]):
                sha = text_hash(text[start:end])
                old = store.db.execute("SELECT family FROM passages WHERE hash=?", (sha,)).fetchone()
                if old:
                    store.union(family, old[0])
                else:
                    store.db.execute("INSERT INTO passages VALUES(?,?)", (sha, family))
        cursor = rowid
        if rowid % 1000 == 0:
            store.set("dedup_cursor", cursor)
            store.set("near_metrics", dict(metrics))
            store.db.commit()
            if metrics["sketched_records"] % 20000 == 0:
                print(f"dedup sketched={metrics['sketched_records']} links={metrics['near_links']}", flush=True)
            check_resources(root, cfg)
    store.set("dedup_cursor", cursor)
    store.set("near_metrics", dict(metrics))
    from .cross_snapshot import reconcile
    reconcile(root,cfg,store)
    store.set("dedup_done", True)
    store.db.commit()


def split_stage(cfg, store):
    if not store.get("dedup_done"):
        raise ValueError("dedup incomplete")
    ratios, seed = cfg["split"]["planned_ratios"], cfg["execution"]["seed"]
    for family, benchmark in store.db.execute("SELECT family,max(benchmark) FROM records GROUP BY family"):
        group = store.root(family)
        value = int(digest([seed, group]), 16) / 2**256
        split = "train" if value < ratios["train"] else "dev" if value < ratios["train"] + ratios["dev"] else "test"
        store.db.execute("INSERT OR REPLACE INTO split_groups VALUES(?,?,?,?)", (family, group, split, benchmark))
    store.db.execute("UPDATE split_groups SET split='test',benchmark=1 WHERE group_id IN (SELECT group_id FROM split_groups WHERE benchmark=1)")
    if cfg['inputs'].get('baseline_snapshots'):
        from .cross_snapshot import constrain_splits
        constrain_splits(store)
    store.db.execute("CREATE INDEX IF NOT EXISTS split_group_id ON split_groups(group_id)")
    store.set("split_done", True)
    store.db.commit()


def final_record(store, record):
    family, group, split, benchmark = store.db.execute("SELECT * FROM split_groups WHERE family=?", (record["source_family"],)).fetchone()
    record["split_group_id"], record["split"] = group, split
    record["metadata"]["benchmark_group"] = bool(benchmark)
    if record["content"]["correct_options"] and store.db.execute("SELECT 1 FROM relations WHERE kind='benchmark_gold_disagreement' AND (left_id=? OR right_id=?) LIMIT 1", (record["record_id"],record["record_id"])).fetchone():
        record["evidence"]["status"] = "conflict"
        record["quality"]["reason_codes"] = sorted(set(record["quality"]["reason_codes"] + ["benchmark_gold_disagreement_pending_expert"]))
    record["dedup"].pop("work_aliases", None)
    record["dedup"].update(near_group=group, representative=store.db.execute(
        "SELECT representative FROM exact_groups WHERE key=?", (record["dedup"]["exact_group"],)).fetchone()[0])
    return seal(record)


def make_chunk(record, start, end, cfg):
    text = record["content"]["text"][start:end]
    doc_version = text_hash(record["content"]["text"])
    version = CHUNKER_VERSION + ":" + digest(cfg["chunking"])
    block = next((b for b in record["metadata"].get("blocks", []) if b["end"] > start), {})
    return {"schema_version": "unified-chunk-v1", "chunk_id": digest([record["doc_id"], doc_version, version, start, end, text_hash(text)]),
            "record_id": record["record_id"], "doc_id": record["doc_id"], "source_id": record["source_id"],
            "source_family": record["source_family"], "split_group_id": record["split_group_id"], "split": record["split"],
            "snapshot_id": record["snapshot_id"], "doc_version": doc_version, "text": text, "text_sha256": text_hash(text),
            "title_path": block.get("title_path", [record["content"]["title"]] if record["content"]["title"] else []),
            "position": {"coordinate_system": "normalized_content_text_unicode_characters", "section": 0,
                         "paragraph": block.get("paragraph", 0)}, "char_start": start, "char_end": end,
            "chunker_version": version, "rights_decision_ref": record["rights"]["decision_ref"],
            "quality_decision_ref": digest(record["quality"]), "oversize": end - start > cfg["chunking"]["soft_max_chars"]}


def chunk_stage(root, cfg, store):
    if not store.get("split_done"):
        raise ValueError("split incomplete")
    cursor = store.get("chunk_cursor") or 0
    attempts = store.get("chunk_attempts") or 0
    query = """SELECT r.rowid,r.payload FROM records r JOIN exact_groups e ON e.representative=r.rid
               WHERE r.rowid>? AND r.state='content_candidate' ORDER BY r.rowid"""
    for rowid, payload in store.db.execute(query, (cursor,)):
        record = final_record(store, Store.unpack(payload))
        if cfg['inputs'].get('baseline_snapshots'):
            from .cross_snapshot import external_exact
            if external_exact(store,record['record_id']):
                cursor=rowid
                continue
        for start, end in chunk_ranges(record["content"]["text"], cfg["chunking"]):
            chunk = make_chunk(record, start, end, cfg)
            validate_chunk(chunk, record)
            if cfg['inputs'].get('baseline_snapshots') and store.db.execute(
                    'SELECT 1 FROM baseline_passages WHERE hash=?',(chunk['text_sha256'],)).fetchone():
                continue
            eligible = int(purpose_decision(record, "index", benchmark_group=record["metadata"]["benchmark_group"])["eligible"])
            old = store.db.execute("SELECT chunk_id,payload,formal_index FROM chunks WHERE text_hash=?", (chunk["text_sha256"],)).fetchone()
            if old:
                previous = json.loads(old[1])
                if previous["text"] != chunk["text"]:
                    raise ValueError("chunk hash collision")
                if previous["split"] != chunk["split"]:
                    raise ValueError("exact passage was not grouped before split")
            if not old or (eligible, chunk["chunk_id"]) > (old[2], old[0]):
                # A permitted representative must use its own reviewed source.
                store.db.execute("INSERT OR REPLACE INTO chunks VALUES(?,?,?,?)", (
                    chunk["text_sha256"], chunk["chunk_id"], dumps(chunk), eligible))
            existing_id = store.db.execute("SELECT payload FROM chunk_links WHERE chunk_id=?", (chunk["chunk_id"],)).fetchone()
            if existing_id and json.loads(existing_id[0])["text"] != chunk["text"]:
                raise ValueError("chunk_id collision")
            store.db.execute("INSERT OR IGNORE INTO chunk_links VALUES(?,?,?,?)", (
                chunk["chunk_id"], chunk["text_sha256"], record["record_id"], dumps(chunk)))
            attempts += 1
        cursor = rowid
        if rowid % 1000 == 0:
            store.set("chunk_cursor", cursor)
            store.set("chunk_attempts", attempts)
            store.db.commit()
            check_resources(root, cfg)
            if rowid % 20000 == 0:
                print(f"chunk cursor={rowid} attempts={attempts}", flush=True)
    store.set("chunk_cursor", cursor)
    store.set("chunk_attempts", attempts)
    store.set("chunk_done", True)
    store.db.commit()


def run(root: Path, config_path: Path, run_id: str, *, stage="all", resume=False,
        dry_run=False, limit=None, sample_manifest: Path | None = None):
    root = root.resolve()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    check_config(cfg)
    locations = paths_for(root, cfg, run_id)
    if dry_run:
        result = {"run_id": run_id, "stages": STAGES, "scope": "plan_only", "locations": {k: str(v) for k, v in locations.items()},
                  "network": cfg["network"]}
        print(dumps(result))
        return result
    for p in locations.values():
        p.mkdir(parents=True, exist_ok=True)
    lock = locations["interim"] / "RUNNING.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise ValueError("run lock exists; check recorded PID before manually recovering it") from exc
    os.write(fd, dumps({"pid": os.getpid(), "started_at": now()}).encode())
    os.close(fd)
    t0, store, finalize = time.perf_counter(), None, False
    invocation = {"started_at": now(), "argv": __import__("sys").argv, "stage": stage, "resume": resume,
                  "limit": limit, "sample_manifest": str(sample_manifest) if sample_manifest else None, "exit_code": None}
    log_path = locations["interim"] / "invocations.jsonl"
    try:
        check_resources(root, cfg)
        if (locations["processed"] / "COMPLETED").exists():
            raise ValueError("completed run is immutable; use validate/report or a new run_id")
        manifest = inventory(root, cfg, locations["interim"] / "input_manifest.json")
        current = code_state(root)
        sample = json.loads(sample_manifest.read_text(encoding="utf-8")) if sample_manifest else None
        scope = ("frozen_first_batch_calibration" if sample else "limited_calibration" if limit is not None
                 else "selected_primary_inputs" if cfg["inputs"].get("selected_paths") is not None
                 else "all_existing_primary_inputs")
        binding = digest([manifest["input_sha256"], digest(cfg), current["processing_sha256"], runtime(), digest(sample), scope])
        store_path = locations["quarantine"] / "state.sqlite"
        if store_path.exists() and not resume:
            raise ValueError("existing state requires --resume; no overwrite")
        store = Store(store_path, binding, cfg["execution"]["sqlite_cache_mib"])
        store.set("scope", scope)
        store.set("code_state", current)
        store.set("config", cfg)
        store.db.commit()
        stages = STAGES if stage == "all" else (stage,)
        for name in stages:
            started = time.perf_counter()
            if name == "inventory":
                continue
            if store.get(name + "_done"):
                continue
            print("stage", name, flush=True)
            if name == "normalize":
                if not normalize_stage(root, cfg, manifest, store, locations, limit=limit, sample=sample):
                    break
            elif name == "dedup":
                dedup_stage(root, cfg, store)
            elif name == "split":
                split_stage(cfg, store)
            elif name == "chunk":
                chunk_stage(root, cfg, store)
            else:
                from .exports import validate_stage, export_stage, report_stage
                if name == "validate":
                    validate_stage(root, cfg, manifest, store, locations)
                elif name == "export":
                    export_stage(root, cfg, manifest, store, locations)
                elif name == "report":
                    report_stage(root, cfg, manifest, store, locations)
            store.set(name + "_elapsed_seconds", round(time.perf_counter() - started, 3))
            store.db.commit()
        invocation["exit_code"] = 0
        finalize = bool(store.get("report_done"))
        return store.get("summary") or {"scope": scope, "normalize_complete": bool(store.get("normalize_done"))}
    except BaseException as exc:
        invocation.update(exit_code=1, error=type(exc).__name__ + ": " + str(exc))
        raise
    finally:
        invocation.update(finished_at=now(), elapsed_seconds=round(time.perf_counter() - t0, 3), peak_memory_mib=round(peak_memory_mib(), 2))
        if store:
            store.db.rollback()
            store.close()
        with log_path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(dumps(invocation) + "\n")
        if finalize:
            from .exports import finalize_run
            finalize_run(root, locations, invocation)
        lock.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("configs/data-full-unification.json"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", choices=("all",) + STAGES, default="all")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--sample-manifest", type=Path)
    args = parser.parse_args(argv)
    result = run(args.root, args.config, args.run_id, stage=args.stage, resume=args.resume,
                 dry_run=args.dry_run, limit=args.limit, sample_manifest=args.sample_manifest)
    print(dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
