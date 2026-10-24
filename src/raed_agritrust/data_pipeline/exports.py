"""Verified exports, pending review packages and truthful aggregate reports."""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from ..evaluation import EvaluationError, load_dataset
from ..evalset import check_training_overlap, load_evalset
from . import PIPELINE_VERSION
from .contract import digest, dumps, file_hash, load_schema, normalize, question_key, text_hash, validate_chunk, validate_record
from .inventory import atomic_json, now, verify_inputs
from .pipeline import check_resources, final_record, peak_memory_mib
from .rights import purpose_decision
from .store import Store


class Writer:
    """Commit shards atomically, then atomically assemble the consumer JSONL.

    Shards are immutable output units. An interrupted export can be rebuilt
    from the committed SQLite state; the run marker remains absent until QA.
    """
    def __init__(self, path: Path, shard_rows: int):
        self.path, self.shard_rows = path, shard_rows
        path.parent.mkdir(parents=True, exist_ok=True)
        self.directory = path.parent / ("." + path.name + ".shards")
        self.directory.mkdir(exist_ok=True)
        self.rows, self.part, self.handle, self.shards = 0, 0, None, []

    def write(self, row):
        if self.handle is None:
            self.temp = self.directory / f"{self.part:06d}.jsonl.partial"
            self.handle = self.temp.open("w", encoding="utf-8", newline="\n")
        self.handle.write(dumps(row) + "\n")
        self.rows += 1
        if self.rows % self.shard_rows == 0:
            self._commit()

    def _commit(self):
        if self.handle:
            self.handle.flush()
            os.fsync(self.handle.fileno())
            self.handle.close()
            final = self.temp.with_suffix("")
            os.replace(self.temp, final)
            self.shards.append(final)
            self.handle = None
            self.part += 1

    def close(self):
        self._commit()
        temporary = self.path.with_name(self.path.name + ".partial")
        sha = hashlib.sha256()
        with temporary.open("wb") as out:
            for shard in self.shards:
                with shard.open("rb") as handle:
                    while block := handle.read(1 << 20):
                        out.write(block)
                        sha.update(block)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, self.path)
        return {"rows": self.rows, "sha256": sha.hexdigest(), "bytes": self.path.stat().st_size,
                "shards": len(self.shards), "encoding": "utf-8", "line_endings": "LF"}


def validate_stage(root, cfg, manifest, store, locations):
    if not store.get("chunk_done"):
        raise ValueError("chunk stage incomplete")
    record_schema = load_schema(root / "docs/data/unified-agri-v1.schema.json")
    chunk_schema = load_schema(root / "docs/data/unified-chunk-v1.schema.json")
    counts, failures = Counter(), []
    for rid, payload in store.db.execute("SELECT rid,payload FROM records ORDER BY rowid"):
        record = final_record(store, Store.unpack(payload))
        validate_record(record, record_schema)
        original = store.original(record["original_text_hash"])
        if text_hash(original) != record["original_text_hash"]:
            raise ValueError("original text hash mismatch")
        counts["validated_records"] += 1
        if counts["validated_records"] % 50000 == 0:
            print("validate records", counts["validated_records"], flush=True)
            check_resources(root, cfg)
    for chunk_id, record_id, payload in store.db.execute("SELECT chunk_id,record_id,payload FROM chunk_links"):
        chunk = json.loads(payload)
        record = final_record(store, store.record(record_id))
        validate_chunk(chunk, record, chunk_schema)
        if record["quality"]["terminal_state"] != "content_candidate":
            raise ValueError("noncandidate emitted a chunk")
        counts["validated_chunk_references"] += 1
    bad = store.db.execute("SELECT group_id FROM split_groups GROUP BY group_id HAVING count(DISTINCT split)>1").fetchone()
    if bad:
        raise ValueError("group split leakage")
    input_counts = dict(store.db.execute("SELECT state,count(*) FROM links GROUP BY state"))
    primary_total = sum(e.get("parsed_records", 0) for e in manifest["files"] if e["role"] == "primary")
    actual_total = sum(input_counts.values())
    if store.get("scope") in ("all_existing_primary_inputs", "selected_primary_inputs") and actual_total != primary_total:
        raise ValueError(f"input conservation failed {actual_total} != {primary_total}")
    if store.db.execute("SELECT count(*) FROM records").fetchone()[0] != counts["validated_records"]:
        raise ValueError("record uniqueness/conservation mismatch")
    verify_inputs(root, manifest, rehash=True)
    store.set("validation", {**dict(counts), "input_terminal_states": input_counts, "input_records": actual_total,
                            "full_primary_denominator": primary_total, "input_conservation": True,
                            "record_id_uniqueness": True, "chunk_id_uniqueness": True,
                            "group_split_leakage": False, "original_hashes_verified": True,
                            "schema_validated": True, "failures": failures})
    store.set("validate_done", True)
    store.db.commit()


def legacy_id_mapping(root, store, writer):
    stats = Counter()
    path = root / "data/kb/knowledge_base.jsonl"
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for line in f:
                old = json.loads(line)
                sha = text_hash(old.get("text", ""))
                match = store.db.execute("SELECT chunk_id,payload FROM chunks WHERE text_hash=?", (sha,)).fetchone()
                resolved = bool(match and json.loads(match[1])["text"] == old.get("text"))
                writer.write({"legacy_file": "data/kb/knowledge_base.jsonl", "old_id": old.get("id"),
                              "new_chunk_id": match[0] if resolved else None,
                              "status": "resolved_exact_text" if resolved else "unresolved_rebuild_gold_required",
                              "old_text_sha256": sha})
                stats["resolved" if resolved else "unresolved"] += 1
    return dict(stats)


def r4_candidates(root, writer, store=None):
    path = root / "data/eval/evaluation_set.jsonl"
    questions = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for pos, line in enumerate(f):
                old = json.loads(line)
                q = normalize(old.get("query", ""))
                key = question_key(q)
                row = questions.setdefault(key, {"item_id": digest(["legacy-eval", key]), "question": q,
                    "context": None, "gold_evidence": [], "gold_answer": old.get("standard_answer", ""),
                    "gold_answer_points": [], "labels": [], "expert_basis": None,
                    "expert_basis_source": "teacher_pending_expert", "answerable": None,
                    "answerable_source": None, "source_family": None, "paraphrase_cluster_id": None,
                    "split": "test", "pesticide_safety": None, "pesticide_case": None,
                    "generation": None, "review_status": "pending",
                    "benchmark_or_eval_origin": True, "legacy_links": [],
                    "reason_codes": ["context_and_independent_evidence_pending", "dimension_reannotation_pending",
                                     "answerability_adjudication_pending", "expert_signoff_pending", "source_rights_pending"]})
                row["legacy_links"].append({"path": path.relative_to(root).as_posix(), "position": pos,
                                            "old_id": old.get("id"), "old_positive_id": old.get("positive_id"),
                                            "legacy_label": old.get("hallucination_type"),
                                            "gold_answer_sha256": text_hash(old.get("standard_answer", ""))})
                if old.get("standard_answer", "") != row["gold_answer"]:
                    row["reason_codes"].append("duplicate_question_gold_conflict")
    legacy_rows = sum(len(r["legacy_links"]) for r in questions.values())
    supplemented = 0
    if store is not None and len(questions) < 500:
        for rid, payload in store.db.execute("SELECT rid,payload FROM records WHERE benchmark=1 AND risk=1 AND source IN ('AgriEval','CROP','LIVED') ORDER BY rid"):
            record = final_record(store, Store.unpack(payload))
            q = record["content"]["question"]
            key = question_key(q)
            if key in questions:
                continue
            questions[key] = {"item_id": digest(["supplemental-benchmark", rid]), "question": q, "context": None,
                "gold_evidence": [], "gold_answer": record["content"]["answer"], "gold_answer_points": [], "labels": [],
                "expert_basis": "原始基准金标，待独立证据与专家复核", "expert_basis_source": "benchmark_reference",
                "answerable": None, "answerable_source": None, "source_family": record["source_family"],
                "paraphrase_cluster_id": None, "split": "test", "pesticide_safety": None, "pesticide_case": None,
                "generation": None, "review_status": "pending", "benchmark_or_eval_origin": True, "legacy_links": [],
                "canonical_record_id": rid, "original_text_ref": record["original_text_ref"],
                "reason_codes": ["context_and_independent_evidence_pending", "dimension_reannotation_pending", "answerability_adjudication_pending", "expert_signoff_pending", "source_rights_pending"]}
            supplemented += 1
            if len(questions) >= 500:
                break
    for key in sorted(questions):
        row = questions[key]
        row["row_sha256"] = digest(row)
        writer.write(row)
    return {"legacy_rows": legacy_rows,
            "unique_pending_questions": len(questions), "merged_duplicate_rows": sum(max(0,len(r["legacy_links"])-1) for r in questions.values()),
            "supplemented_raw_benchmark_candidates": supplemented,
            "expert_verified": 0, "formal_r4": 0,
            "reannotation_status": "pending_content_review_no_mechanical_label_mapping"}


def loader_checks(root, locations, *, include_legacy=True):
    p = locations["processed"]
    checks = {}
    consumers = [
        ("retrieval-eval-v1", lambda: load_dataset(p / "retrieval/retrieval-corpus.jsonl", p / "retrieval/retrieval-queries.jsonl", p / "retrieval/retrieval-qrels.jsonl", manifest_path=p / "retrieval/manifest.json")),
        ("r4-evalset-v1", lambda: load_evalset(p / "evaluation/r4_frozen.jsonl", manifest_path=p / "evaluation/manifest.json")),
    ]
    if include_legacy:
        consumers.append(("legacy-r4-v1", lambda: load_evalset(root / "data/eval/evaluation_set.jsonl")))
    for name, consumer in consumers:
        try:
            consumer()
            checks[name] = {"passed": True}
        except EvaluationError as exc:
            checks[name] = {"passed": False, "error": str(exc), "expected_block": True}
    return checks


def export_stage(root, cfg, manifest, store, locations):
    if not store.get("validate_done"):
        raise ValueError("validation incomplete")
    n = cfg["execution"]["export_shard_rows"]
    names = {
        "canonical": ("quarantine", "canonical_records.jsonl"),
        "qa_candidates": ("quarantine", "ordinary_qa_candidates.jsonl"),
        "distill_candidates": ("quarantine", "distillation_candidates.jsonl"),
        "review": ("quarantine", "needs_review.jsonl"), "rejected": ("quarantine", "rejected_content.jsonl"),
        "parse_failed": ("quarantine", "parse_failed.jsonl"), "blocked": ("quarantine", "blocked_purpose.jsonl"),
        "review_package": ("quarantine", "review_package.jsonl"), "r4": ("quarantine", "r4_candidates.jsonl"),
        "chunks": ("quarantine", "candidate_chunks.jsonl"),
        "chunk_links": ("interim", "chunk_source_links.jsonl"),
        "ledger": ("interim", "processing_ledger.jsonl"), "links": ("interim", "source_links.jsonl"),
        "groups": ("interim", "dedup_groups.jsonl"), "splits": ("interim", "split_groups.jsonl"),
        "mapping": ("interim", "id_mapping.jsonl"),
        "formal_chunks": ("processed", "corpus/chunks.jsonl"),
        "retrieval_corpus": ("processed", "retrieval/retrieval-corpus.jsonl"),
        "queries": ("processed", "retrieval/retrieval-queries.jsonl"),
        "qrels": ("processed", "retrieval/retrieval-qrels.jsonl"),
        "qa_train": ("processed", "training/ordinary_qa_train.jsonl"),
        "distill_train": ("processed", "training/accepted_distillation_train.jsonl"),
        "distill_dev": ("processed", "training/accepted_dev.jsonl"),
        "messages": ("processed", "training/framework_views/messages.jsonl"),
        "r4_formal": ("processed", "evaluation/r4_frozen.jsonl")}
    writers = {key: Writer(locations[place] / file, n) for key, (place, file) in names.items()}
    counts, source_counts, purposes, strata = Counter(), defaultdict(Counter), defaultdict(Counter), Counter()
    distributions = {k: Counter() for k in ("character_lengths", "publication_years", "crop_slots", "region_slots", "domain_signals", "authority_levels")}
    samples = defaultdict(list)
    for rid, source, state, payload in store.db.execute("SELECT rid,source,state,payload FROM records ORDER BY rowid"):
        row = final_record(store, Store.unpack(payload))
        writers["canonical"].write(row)
        counts["canonical_unique_records"] += 1
        source_counts[source]["canonical_records"] += 1
        source_counts[source][state] += 1
        source_counts[source]["high_risk"] += row["quality"]["rule_signals"]["high_risk"]
        source_counts[source]["language:" + row["metadata"]["language"]] += 1
        length = len(row["content"]["text"])
        length_bucket = "0-24" if length < 25 else "25-199" if length < 200 else "200-1199" if length < 1200 else "1200-1999" if length < 2000 else "2000-7999" if length < 8000 else "8000+"
        distributions["character_lengths"][length_bucket] += 1
        dates = row["metadata"].get("dates", [])
        years = sorted({m.group() for date in dates for m in __import__("re").finditer(r"\b(?:19|20)\d{2}\b", date)})
        for year in years or ["unknown"]:distributions["publication_years"][year] += 1
        distributions["crop_slots"]["upstream_provided" if row["metadata"]["crop"] else "unknown"] += 1
        distributions["region_slots"]["upstream_provided" if row["metadata"]["region"] else "unknown"] += 1
        for term in row["quality"]["rule_signals"]["domain_terms"] or ["none"]:distributions["domain_signals"][term] += 1
        distributions["authority_levels"][row["metadata"].get("evidence_class", "unknown")] += 1
        representative = row["dedup"]["representative"] == rid
        source_counts[source]["deduplicated_records"] += representative
        source_counts[source]["pending_rights"] += any(not v["eligible"] for v in row["rights"]["purposes"].values())
        source_counts[source]["pending_evidence"] += row["evidence"]["status"] != "verified"
        source_counts[source]["pending_expert"] += row["quality"]["status"] != "expert_verified"
        counts["benchmark_or_eval_records"] += row["metadata"]["benchmark_or_eval_origin"]
        purpose = {p: purpose_decision(row, p, benchmark_group=row["metadata"]["benchmark_group"])
                   for p in row["rights"]["purposes"]}
        writers["blocked"].write({"record_id": rid, "purposes": purpose})
        for p, verdict in purpose.items():
            purposes[p]["eligible" if verdict["eligible"] else "blocked"] += 1
            for reason in verdict["reason_codes"]:
                purposes[p]["reason:" + reason.split(":", 1)[0]] += 1
        if row["record_type"] == "qa" and state == "content_candidate" and representative:
            writers["qa_candidates"].write({"record_id": rid, "source_family": row["source_family"],
                                           "split": row["split"], "question": row["content"]["question"], "answer": row["content"]["answer"],
                                           "benchmark_or_eval_origin": row["metadata"]["benchmark_or_eval_origin"],
                                           "evidence_status": row["evidence"]["status"], "r3_eligible": False})
        if representative and row["record_type"] == "qa" and row["split"] == "train" and purpose["train"]["eligible"]:
            from .training import ordinary_qa_messages
            view = ordinary_qa_messages(row, cfg["training_view"])
            writers["qa_train"].write({"sample_id": rid, "question": row["content"]["question"], "answer": row["content"]["answer"],
                                     "source_family": row["source_family"], "split": "train", "counts_as_r3": False})
            writers["messages"].write(view)
            counts["formal_ordinary_qa_train"] += 1
        if state == "content_candidate" and representative and not row["metadata"]["benchmark_group"]:
            writers["distill_candidates"].write({"record_id": rid, "source_family": row["source_family"], "split": row["split"],
                "status": "source_preparation_only", "question": None, "answer": None, "three_filter_verdicts": None,
                "rights_decision_ref": row["rights"]["decision_ref"], "generation": "not_run", "r3_eligible": False})
        short = {"record_id": rid, "source": source, "terminal_state": state, "reason_codes": row["quality"]["reason_codes"],
                 "canonical_ref": row["original_text_ref"], "quality_decision_ref": digest(row["quality"])}
        if state in ("rejected_content", "needs_review"):
            writers["rejected" if state == "rejected_content" else "review"].write(short)
        stratum = (source, state, (row["quality"]["reason_codes"] or ["candidate_pending_factual_review"])[0], row["metadata"]["language"], row["quality"]["rule_signals"]["high_risk"])
        strata[stratum] += 1
        score = digest([cfg["execution"]["seed"], rid])
        # Deterministic bottom-k, with actual inclusion probability k/N.
        bucket = samples[stratum]
        if len(bucket) < 10 or score < bucket[-1][0]:
            bucket.append((score, rid))
            bucket.sort()
            del bucket[10:]
        if counts["canonical_unique_records"] % 50000 == 0:
            print("export records", counts["canonical_unique_records"], flush=True)
            check_resources(root, cfg)
    for stratum in sorted(samples):
        for score, rid in samples[stratum]:
            row = final_record(store, store.record(rid))
            writers["review_package"].write({"record": row, "stratum": list(stratum), "population": strata[stratum],
                "sample_count": len(samples[stratum]), "inclusion_probability": len(samples[stratum])/strata[stratum],
                "selection_hash": score, "reviewers": [], "review_decisions": [], "agreement": "not_measured"})
    for rid, source, state, payload in store.db.execute("SELECT rid,source,state,payload FROM links ORDER BY rowid"):
        link = json.loads(payload)
        writers["links"].write(link)
        writers["ledger"].write({k: link.get(k) for k in ("locator_key", "record_id", "path", "position", "source_hash", "source", "terminal_state", "reason_codes")})
        source_counts[source]["input_records"] += 1
        source_counts[source]["input_terminal:" + state] += 1
        if state == "parse_failed":
            writers["parse_failed"].write(link)
        else:
            source_counts[source]["parsed_success"] += 1
    for sha, cid, payload, eligible in store.db.execute("SELECT * FROM chunks ORDER BY text_hash"):
        chunk = json.loads(payload)
        writers["chunks"].write(chunk)
        counts["candidate_unique_chunks"] += 1
        row = store.record(chunk["record_id"])
        source_counts[row["metadata"]["dataset"]]["candidate_unique_chunks"] += 1
        if eligible:
            if row["metadata"].get("benchmark_or_eval_origin"):
                raise EvaluationError("test QA cannot enter consultation index")
            writers["formal_chunks"].write(chunk)
            writers["retrieval_corpus"].write({k: chunk[k] for k in ("chunk_id", "doc_id", "text", "split", "source_id", "title_path", "position")})
            counts["formal_index_chunks"] += 1
    for payload, in store.db.execute("SELECT payload FROM chunk_links ORDER BY chunk_id"):
        chunk = json.loads(payload)
        writers["chunk_links"].write({k: chunk[k] for k in ("chunk_id", "text_sha256", "record_id", "doc_id", "source_id", "source_family", "split_group_id", "split", "snapshot_id", "char_start", "char_end")})
    for key, rep, number in store.db.execute("SELECT exact_key,e.representative,count(*) FROM records r JOIN exact_groups e ON e.key=r.exact_key GROUP BY exact_key HAVING count(*)>1"):
        writers["groups"].write({"exact_group": key, "representative": rep, "member_count": number, "source_links": "state.sqlite#links"})
    for left, right, kind, score in store.db.execute("SELECT * FROM relations ORDER BY left_id,right_id"):
        writers["groups"].write({"left": left, "right": right, "kind": kind, "score": score, "action": "group_only_preserve_variants"})
    for family, group, split, benchmark in store.db.execute("SELECT * FROM split_groups ORDER BY family"):
        writers["splits"].write({"source_family": family, "split_group_id": group, "split": split, "benchmark_group": bool(benchmark)})
    if cfg["inputs"].get("selected_paths") is not None:
        mapping = {"status": "skipped_outside_selected_batch"}
        r4 = {"status": "skipped_outside_selected_batch", "formal_r4": 0,
              "legacy_rows": 0, "unique_pending_questions": 0}
    else:
        mapping = legacy_id_mapping(root, store, writers["mapping"])
        r4 = r4_candidates(root, writers["r4"], store)
    files = {}
    for key, writer in writers.items():
        info = writer.close()
        info.update(path=writer.path.relative_to(root).as_posix(), role="formal" if names[key][0] == "processed" else "quarantine" if names[key][0] == "quarantine" else "metadata_sidecar")
        files[key] = info
    for name, payload in (
        ("retrieval/manifest.json", {"synthetic": False, "protocol_version": "retrieval-eval-v1", "status": "empty_blocked_by_rights_and_review", "relevance_grades": {"1": "expert_relevant", "2": "expert_core_evidence"}}),
        ("evaluation/manifest.json", {"synthetic": False, "protocol_version": "r4-evalset-v1", "expert_review_status": "none", "status": "pending_rights_evidence_and_expert"}),
        ("training/framework_views/manifest.json", {**cfg["training_view"], "rows": counts["formal_ordinary_qa_train"], "status": "empty_no_accepted_training_samples" if not counts["formal_ordinary_qa_train"] else "ordinary_qa_view", "token_length_distribution": "not_measured_no_pinned_tokenizer", "silent_truncation": False}),
    ):
        atomic_json(locations["processed"] / name, payload)
    counts.update({"candidate_unique_chunks": 0, "formal_index_chunks": 0, "formal_ordinary_qa_train": 0,
                   "formal_r3_samples": 0, "formal_r4_items": 0, "teacher_calls": 0, "expert_verified": 0})
    summary = {"pipeline_version": PIPELINE_VERSION, "scope": store.get("scope"), "counts": dict(counts),
        "distributions": {k:dict(v) for k,v in distributions.items()},
        "distribution_note": "domain terms and multiple publication years may overlap; authority class is source type, not expert endorsement",
        "index_coverage": {"indexed":counts["formal_index_chunks"],"eligible_denominator":counts["formal_index_chunks"],"candidate_denominator":counts["candidate_unique_chunks"],"coverage":None if not counts["formal_index_chunks"] else 1.0,"row_truncation":False},
        "per_source": {s: dict(c) for s, c in sorted(source_counts.items())},
        "purpose_decisions": {p: dict(c) for p, c in purposes.items()}, "validation": store.get("validation"),
        "near_duplicate": {**(store.get("near_metrics") or {}), "global_recall": "not_measured",
                           "algorithm": "global_disk_anchor_candidates_verified_sequence_similarity", "translation_or_semantic_rewrite_recall": "not_measured",
                           "action": "preserve_variants_group_splits", "candidate_cap": cfg["dedup"]["near_max_candidates"]},
        "r4_migration": r4, "id_mapping": mapping,
        "grounding_rate": "not_measured", "facts_accuracy": "not_measured", "expert_error_rates": "not_measured",
        "input_manifest_sha256": manifest["input_sha256"], "config_sha256": digest(cfg),
        "requirements": {"R1": {"status": "blocked_by_rights", "qualified": counts["formal_index_chunks"], "gap": 1000000-counts["formal_index_chunks"]},
                         "R3": {"status": "blocked_by_rights_and_evidence", "qualified": 0, "gap": 20000, "grounding_rate": "not_measured"},
                         "R4": {"status": "pending_expert_review", "qualified": 0, "gap": 500},
                         "R2": "not_measured", "R5": "not_measured", "R6": "not_measured", "R7": "pending_metric_definition"},
        "limitations": ["automated_quality_signals_not_fact_certification", "near_duplicate_global_recall_not_validated",
                        "translations_and_semantic_paraphrases_not_certified", "rights_status_not_modified",
                        "no_external_teacher_embedding_new_collection_gpu_or_training", "no_pinned_tokenizer_character_units_only",
                        "formal_empty_sets_are_blocks_not_successful_research_evaluations"]}
    summary["consumer_checks"] = loader_checks(root, locations, include_legacy=cfg["inputs"].get("selected_paths") is None)
    from .training import validate_messages_file
    summary["consumer_checks"]["training-messages"] = validate_messages_file(locations["processed"] / "training/framework_views/messages.jsonl")
    store.set("summary", summary)
    store.set("export_files", files)
    store.set("export_done", True)
    store.db.commit()
    atomic_json(locations["processed"] / "summary.json", summary)
    atomic_json(locations["processed"] / "dataset_manifest.json", {"schema_version": "dataset-manifest-v1", "files": files,
        "input_sha256": manifest["input_sha256"], "config_sha256": digest(cfg), "code": store.get("code_state"),
        "scope": store.get("scope"), "formal_counts": {k: v for k, v in counts.items() if k.startswith("formal_")},
        "relationships": "primary_raw_to_canonical_to_grouped_chunks; old_pool_kb_eval_and_teacher_diagnostic_only"})


def report_stage(root, cfg, manifest, store, locations):
    if not store.get("export_done"):
        raise ValueError("export incomplete")
    summary = store.get("summary")
    r4_note = ("本批仅处理 selected_paths；未迁入旧 KB 映射或旧评测题，不把其数量算作本批新增。"
               if cfg["inputs"].get("selected_paths") is not None else
               f"旧评测 {summary['r4_migration']['legacy_rows']} 行合并为 {summary['r4_migration']['unique_pending_questions']} 个待审问题。标签、独立上下文、证据、可答性、农药 case 与专家签认没有凭空补齐；r4_candidates 明确不满足冻结契约。")
    report = ["# 全量统一数据处理实测报告", "", f"客户端日期：{cfg['execution']['client_date']}（Asia/Shanghai）。范围：`{store.get('scope')}`。", "",
              "正式 index、普通 QA 训练、R3、R4 的合格数量均为 0；候选内容不计作课题验收。来源台账保持原状态，教师调用为 0。", "",
              "| 来源 | 原始输入行 | 解析成功 | 候选记录 | 待审 | 拒绝 | 题录 | 去重后记录 | 唯一候选 chunk |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for source, c in summary["per_source"].items():
        report.append("| " + source + " | " + " | ".join(str(c.get(k, 0)) for k in (
            "input_records", "parsed_success", "content_candidate", "needs_review", "rejected_content", "metadata_only", "deduplicated_records", "candidate_unique_chunks")) + " |")
    report += ["", "输入行终态与去重后规范记录是不同统计单位。重复输入及内容重复的互斥终态见 reviewed-summary.json；多用途阻断原因可重叠，不相加作总量。",
               "", f"生成尝试 {store.get('chunk_attempts')}；最终正文精确不同候选 chunk {summary['counts']['candidate_unique_chunks']}。",
               "", "原始 XML 使用命名空间实际解析计数；网页按全部快照文件盘点，不局限 .html/.htm。原始 QA 保留完整选项键和正确集合。AgriEval 使用真实 GitHub 来源，修复旧池将其指向 CROP 的 source_id。",
               "", r4_note,
               "", "已实际调用两个冻结 loader。正式空出口分别返回“语料为空”和“评测集为空”，保留原 guard 和原始失败信息。没有据此输出 Hit@5、接地率或模型收益。",
               "", "精确去重覆盖全部规范源记录和最终候选 chunk；near 方法使用全局磁盘候选索引并做相似度复核，只聚类不删除差异内容。召回率、跨语种翻译与语义改写覆盖未验证，候选上限及溢出数已披露。",
               "", "按来源、终态、语种和风险输出确定性分层复核包，逐项附 k/N 抽样概率；无人复核，误删/误留与专家一致率均为 not_measured。",
               "", "R1 尚缺 1,000,000 正式片段；R3 尚缺 20,000 合格样本及专家校准接地率；R4 尚缺 500 正式独立题及 >=100 农药题的可靠金标。先补许可证据及来源审查，再补独立证据与专家审核；本轮不新采集、不外发资料。",
               "", "精确计数、所有 hash、终态、用途拒绝码与 loader 结果见 reviewed-summary.json。原文和候选留 Git 忽略目录；SQLite original_text_ref 可由 Store.original 解析并已逐项核验哈希。"]
    for file, lines in (
        ("report.zh-CN.md", report),
        ("data-card.md", ["# 数据卡", "", "规范正文与未经审查内容仅保存在本地隔离层。质量、权利、证据和专家四轴分离。",
                          "", "记录使用 unified-agri-v1；片段使用 unified-chunk-v1。偏移是清洗正文 Unicode 字符索引，非 XML 页码或原始字节。无 OCR、无生成、无训练。",
                          "", "metadata 仅用于文献发现；QA 是未接地普通候选；研究摘要不代替有效农药登记标签。基准、测试 QA、support 和教师基准改写均禁止正式训练或咨询索引。",
                          "", "依赖 Python/SQLite 标准库及已安装 pyarrow 21.0.0。原始库 revision 和逐文件 SHA 见受控 input_manifest。许可声明不等于来源批准。"]),
        ("reproduction.md", ["# 复现", "", "```powershell", "$env:PYTHONPATH='src'", "$env:PYTHONIOENCODING='utf-8'",
                            f"& 'G:/Languages/Anaconda/Anaconda/python.exe' -m raed_agritrust.cli data-unify --config configs/data-full-unification.json --run-id NEW_RUN_ID", "```",
                            "", "采用新 run_id，禁止覆盖已完成快照。中断后同输入、配置、代码及运行时使用 --resume；SQLite 事务恢复提交位置、全部 exact/near/source/group 状态。",
                            "", "意外终止留下 RUNNING.lock 时，核对其 PID 已退出后才删除该单一锁文件，再 --resume；其他数据不删。已完成快照禁止修改。",
                            "", "旧 KB/评测及首批文件完整保留。COMPLETED 表示无 --limit/--sample-manifest 的声明输入全部处理完毕；selected_primary_inputs 仅覆盖配置 selected_paths，不代表全库完成或科研验收。"]),
    ):
        dest = locations["report"] / file
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    atomic_json(locations["report"] / "reviewed-summary.json", summary)
    store.set("report_done", True)
    store.db.commit()
    run_manifest = {"run_id": locations["processed"].name, "finished_at": now(), "client_date": cfg["execution"]["client_date"],
                    "scope": store.get("scope"), "input_sha256": manifest["input_sha256"], "code": store.get("code_state"),
                    "config_sha256": digest(cfg), "peak_memory_mib": round(peak_memory_mib(), 2),
                    "stage_seconds": {s: store.get(s + "_elapsed_seconds") for s in ("normalize", "dedup", "split", "chunk", "validate", "export")},
                    "dataset_manifest_sha256": file_hash(locations["processed"] / "dataset_manifest.json"),
                    "output_files_bytes": sum(v["bytes"] for v in store.get("export_files").values()),
                    "status": "processing_completed_acceptance_blocked", "teacher_calls": 0, "training_runs": 0}
    atomic_json(locations["processed"] / "run_manifest.json", run_manifest)


def finalize_run(root, locations, invocation):
    """Hash closed original-text storage before the only completion marker."""
    manifest_path = locations["processed"] / "dataset_manifest.json"
    dataset = json.loads(manifest_path.read_text(encoding="utf-8"))
    state = locations["quarantine"] / "state.sqlite"
    dataset["files"]["original_text_storage"] = {"path": state.relative_to(root).as_posix(), "role": "quarantine_originals_and_state",
        "sha256": file_hash(state), "bytes": state.stat().st_size, "rows": None, "format": "sqlite3_zlib_utf8"}
    atomic_json(manifest_path, dataset)
    run_path = locations["processed"] / "run_manifest.json"
    run_manifest = json.loads(run_path.read_text(encoding="utf-8"))
    run_manifest.update(dataset_manifest_sha256=file_hash(manifest_path), finished_at=now(),
                        last_invocation=invocation, state_bytes=state.stat().st_size,
                        invocation_log_sha256=file_hash(locations["interim"] / "invocations.jsonl"))
    atomic_json(run_path, run_manifest)
    marker = "COMPLETED" if dataset["scope"] in ("all_existing_primary_inputs", "selected_primary_inputs") else "CALIBRATION_COMPLETED"
    atomic_json(locations["processed"] / marker, {"dataset_manifest_sha256": run_manifest["dataset_manifest_sha256"],
                                               "run_manifest_sha256": file_hash(run_path), "scope": dataset["scope"]})


def verify_run(root: Path, directory: Path):
    marker = directory / "COMPLETED"
    if not marker.exists():
        marker = directory / "CALIBRATION_COMPLETED"
    completion = json.loads(marker.read_text(encoding="utf-8"))
    manifest = directory / "dataset_manifest.json"
    if file_hash(manifest) != completion["dataset_manifest_sha256"]:
        raise ValueError("completed dataset manifest hash mismatch")
    if file_hash(directory / "run_manifest.json") != completion["run_manifest_sha256"]:
        raise ValueError("completed run manifest hash mismatch")
    files = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    for entry in files.values():
        path = root / entry["path"]
        if path.stat().st_size != entry["bytes"] or file_hash(path) != entry["sha256"]:
            raise ValueError("output snapshot mismatch: " + entry["path"])
    return {"passed": True, "verified_output_files": len(files), "scope": completion["scope"]}
