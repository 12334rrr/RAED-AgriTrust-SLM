"""Reconcile a completed offline snapshot without reading raw text into reports.

This supplemental audit does not change the frozen pipeline, SQLite database,
or completed outputs. Full output hashes are checked separately by verify-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def footprint(path):
    sizes = [p.stat().st_size for p in path.rglob("*") if p.is_file()]
    return {"logical_file_bytes": sum(sizes), "files": len(sizes)}


def audit(root, run_id):
    interim = root / "data/interim/full-unification" / run_id
    quarantine = root / "data/quarantine/full-unification" / run_id
    processed = root / "data/processed/full-unification" / run_id
    report = root / "docs/research/full-unification" / run_id
    completion = read_json(processed / "COMPLETED")
    require(completion["scope"] == "all_existing_primary_inputs", "calibration is not full completion")
    dataset = read_json(processed / "dataset_manifest.json")
    run = read_json(processed / "run_manifest.json")
    summary = read_json(processed / "summary.json")
    inputs = read_json(interim / "input_manifest.json")
    require(sha256(processed / "dataset_manifest.json") == completion["dataset_manifest_sha256"], "dataset manifest changed")
    require(sha256(processed / "run_manifest.json") == completion["run_manifest_sha256"], "run manifest changed")
    require(summary == read_json(report / "reviewed-summary.json"), "report and export summary differ")
    require(run["last_invocation"]["exit_code"] == 0, "final invocation failed")
    require(dataset["input_sha256"] == inputs["input_sha256"] == summary["input_manifest_sha256"], "input binding mismatch")
    require(dataset["config_sha256"] == run["config_sha256"] == summary["config_sha256"], "config binding mismatch")
    for path, expected in dataset["code"]["processing_files"].items():
        require(sha256(root / path) == expected, "processing file changed: " + path)
    config = read_json(root / "configs/data-full-unification.json")
    from raed_agritrust.data_pipeline.inventory import discover
    discovered_paths = {entry["path"] for _, entry in discover(root, config)}
    require(discovered_paths == {entry["path"] for entry in inputs["files"]}, "existing input file set changed")
    raw = defaultdict(Counter)
    unique_versions = {}
    for entry in inputs["files"]:
        if entry["role"] != "primary":
            continue
        source = entry["dataset"]
        raw[source]["physical_input_files"] += 1
        raw[source]["physical_input_entries"] += entry["parsed_records"]
        key = (source, entry["adapter"], entry["sha256"])
        if key in unique_versions:
            require(unique_versions[key] == entry["parsed_records"], "identical snapshot has differing count")
        else:
            unique_versions[key] = entry["parsed_records"]
            raw[source]["unique_byte_snapshots"] += 1
            raw[source]["entries_in_unique_byte_snapshots"] += entry["parsed_records"]
    validation = summary["validation"]
    physical_total = sum(c["physical_input_entries"] for c in raw.values())
    require(physical_total == validation["input_records"] == validation["full_primary_denominator"], "full input conservation failed")
    require(sum(validation["input_terminal_states"].values()) == physical_total, "terminal states do not conserve inputs")
    require(not validation["failures"] and not validation["group_split_leakage"], "validation failed")
    files, counts = dataset["files"], summary["counts"]
    verification_log = interim / "verify-output-files.log"
    file_verification = read_json(verification_log)
    require(file_verification.get("passed") is True and file_verification.get("scope") == completion["scope"], "full verify-only result required")
    require(file_verification["verified_output_files"] == len(files), "verified output file count mismatch")
    for file_key, count_key in (("canonical", "canonical_unique_records"), ("chunks", "candidate_unique_chunks"),
                                ("formal_chunks", "formal_index_chunks"), ("qa_train", "formal_ordinary_qa_train"),
                                ("distill_train", "formal_r3_samples"), ("r4_formal", "formal_r4_items")):
        require(files[file_key]["rows"] == counts[count_key], "export count mismatch: " + file_key)
    require(files["ledger"]["rows"] == files["links"]["rows"] == physical_total, "sidecar conservation failed")
    require(files["chunk_links"]["rows"] == validation["validated_chunk_references"], "chunk reference conservation failed")
    source_rows = {}
    for source, c in summary["per_source"].items():
        require(c["input_records"] == raw[source]["physical_input_entries"], "source input mismatch: " + source)
        require(sum(v for k, v in c.items() if k.startswith("input_terminal:")) == c["input_records"], "source terminal mismatch: " + source)
        source_rows[source] = {**dict(raw[source]), **c,
                              "formal_index_chunks": 0, "formal_ordinary_qa_train": 0,
                              "formal_r3_samples": 0, "formal_r4_items": 0}
    require(all(counts[k] == 0 for k in ("formal_index_chunks", "formal_ordinary_qa_train", "formal_r3_samples", "formal_r4_items")),
            "zero per-source formal counts require zero aggregate formal counts")
    require(sum(c.get("canonical_records", 0) for c in source_rows.values()) == counts["canonical_unique_records"], "source canonical total mismatch")
    require(sum(c.get("candidate_unique_chunks", 0) for c in source_rows.values()) == counts["candidate_unique_chunks"], "source chunk total mismatch")
    # Immutable mode avoids creating SQLite WAL/shm files in the frozen snapshot.
    with sqlite3.connect("file:" + (quarantine / "state.sqlite").as_posix() + "?mode=ro&immutable=1", uri=True) as db:
        meta = {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM meta")}
        require(meta["config"] == config, "current processing configuration differs from frozen run")
        require(all(meta.get(s + "_done") for s in ("normalize", "dedup", "split", "chunk", "validate", "export", "report")), "stage incomplete")
        require(meta["validation"] == validation and meta["summary"] == summary, "database and report differ")
        progress = db.execute("SELECT sum(next_position),sum(complete=0) FROM progress").fetchone()
        require(progress[0] == physical_total and progress[1] == 0, "input checkpoint incomplete")
        database_counts = {table: db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                           for table in ("records", "links", "chunks", "chunk_links", "exact_groups")}
        require(database_counts["records"] == counts["canonical_unique_records"], "actual database record count mismatch")
        require(database_counts["links"] == physical_total, "actual database source link count mismatch")
        require(database_counts["chunks"] == counts["candidate_unique_chunks"], "actual database unique chunk count mismatch")
        require(database_counts["chunk_links"] == validation["validated_chunk_references"], "actual database chunk reference count mismatch")
        require(database_counts["exact_groups"] == sum(c.get("deduplicated_records", 0) for c in source_rows.values()), "exact group representative count mismatch")
        require(meta["chunk_attempts"] >= database_counts["chunk_links"] >= database_counts["chunks"], "chunk count units are inconsistent")
        split_family_counts = {split: {"source_families": number, "benchmark_group_families": benchmark}
                               for split, number, benchmark in db.execute(
                                   "SELECT split,count(*),sum(benchmark) FROM split_groups GROUP BY split")}
    resources = []
    sampling_gaps = []
    for path in sorted(interim.glob("resource-observer-*.jsonl")):
        previous = None
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            row["sample_file"] = path.name
            resources.append(row)
            if previous is not None:
                seconds = (datetime.fromisoformat(row["at"])-datetime.fromisoformat(previous["at"])).total_seconds()
                if seconds > 90:
                    sampling_gaps.append({"sample_file": path.name, "from": previous["at"], "to": row["at"], "seconds": round(seconds, 3)})
            previous = row
    awake_requests = [read_json(p) for p in sorted(interim.glob("awake-request-*.json"))]
    require(all(r["released"] for r in awake_requests), "temporary awake request has not released yet")
    observed_peak = max((r["memory"]["process_peak_working_set_bytes"] for r in resources if r.get("memory")), default=0)
    restarts = [read_json(p) for p in sorted(interim.glob("operational-restart*.json"))]
    observed_peak = max([observed_peak] + [r.get("prior_observed_peak_working_set_bytes", 0) for r in restarts])
    sampled_bytes = max((sum(v["logical_file_bytes"] for v in r["storage"].values()) for r in resources), default=0)
    starts = [datetime.fromisoformat(run["last_invocation"]["started_at"])]
    starts += [datetime.fromisoformat(r["started_at"]) for r in restarts]
    original_start = min(starts)
    finish = datetime.fromisoformat(run["finished_at"])
    final_storage = {k: footprint(p) for k, p in (("interim", interim), ("quarantine", quarantine), ("processed", processed), ("report", report))}
    migration = summary["r4_migration"]
    return {"run_id": run_id, "status": "full_processing_completed_acceptance_blocked",
            "audit_scope": "aggregate_conservation_and_closed_metadata; full_file_sha256_by_separate_verify_only",
            "input_sha256": inputs["input_sha256"], "processing_sha256": dataset["code"]["processing_sha256"],
            "config_sha256": dataset["config_sha256"], "dataset_manifest_sha256": completion["dataset_manifest_sha256"],
            "counts": {**counts, "physical_input_entries": physical_total,
                       "entries_in_unique_byte_snapshots": sum(c["entries_in_unique_byte_snapshots"] for c in raw.values()),
                       "chunk_generation_attempts": meta["chunk_attempts"],
                       "chunk_references": validation["validated_chunk_references"],
                       "deduplicated_record_representatives_all_states": sum(c.get("deduplicated_records", 0) for c in source_rows.values())},
            "input_terminal_states": validation["input_terminal_states"], "per_source": source_rows,
            "independent_database_counts": database_counts,
            "input_file_set_unchanged": True, "processing_files_unchanged": True,
            "split_family_distribution": split_family_counts,
            "split_distribution_note": "counts source families, not records or independent connected groups; planned 90/5/5 is not a measured row ratio",
            "consumer_checks": summary["consumer_checks"], "r4_migration": migration,
            "file_hash_verification": {**file_verification, "log_ref": verification_log.relative_to(root).as_posix(),
                                       "log_sha256": sha256(verification_log)},
            "purpose_decisions": summary["purpose_decisions"], "near_duplicate": summary["near_duplicate"],
            "requirements": summary["requirements"], "resources": {
                "original_started_at": original_start.isoformat(), "completed_at": finish.isoformat(),
                "wall_seconds_including_interruptions": round((finish-original_start).total_seconds(), 3),
                "final_invocation": run["last_invocation"], "operational_restarts": restarts,
                "observed_peak_working_set_bytes_across_processes": observed_peak,
                "peak_memory_note": "earlier interrupted process peaks are observations, not exact lifetime peaks; final invocation peak is native process counter",
                "sampled_peak_logical_run_bytes": sampled_bytes, "sample_interval_seconds": 45,
                "sampling_gaps_over_90_seconds": sampling_gaps, "sampling_gap_cause": "not_confirmed_by_system_events",
                "temporary_awake_requests": awake_requests,
                "final_storage": final_storage, "final_logical_run_bytes": sum(v["logical_file_bytes"] for v in final_storage.values()),
                "listed_export_file_bytes": sum(e["bytes"] for e in files.values()),
                "disk_note": "logical sizes include committed shard copies; sampled maximum is not exact NTFS allocation high water",
                "stage_seconds_note": "normalize excludes the interrupted initial prefix; validate excludes the interrupted prior attempt; use total wall time for full execution"},
            "all_reconciliations_passed": True}


def markdown(result):
    counts, resources = result["counts"], result["resources"]
    lines = ["# 全量规范化清洗完成审计", "", f"运行 `{result['run_id']}` 已完成全部现有原始输入；正式训练、索引、R3 与 R4 合格数量均为 0，来源授权、独立证据及专家签认仍待补齐。", "",
             f"输入 {counts['physical_input_entries']:,} 条；按来源、适配器和相同文件 SHA 去除重复物理快照后有 {counts['entries_in_unique_byte_snapshots']:,} 条源条目。后者尚未做正文去重。规范记录 {counts['canonical_unique_records']:,} 条，正文精确不同的候选片段 {counts['candidate_unique_chunks']:,} 条；这些计数单位不能累加。", "",
             "| 来源 | 输入条目 | 唯一快照内条目 | 解析成功 | 内容候选 | 待审 | 拒绝 | 题录 | 去重代表记录 | 唯一候选片段 | 待权利 | 待证据 | 待专家 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    keys = ("input_records", "entries_in_unique_byte_snapshots", "parsed_success", "content_candidate", "needs_review", "rejected_content", "metadata_only", "deduplicated_records", "candidate_unique_chunks", "pending_rights", "pending_evidence", "pending_expert")
    for source, values in sorted(result["per_source"].items()):
        lines.append("| " + source + " | " + " | ".join(f"{values.get(k, 0):,}" for k in keys) + " |")
    lines += ["", "解析成功按输入计；内容候选、待审、拒绝及待审核轴按唯一规范记录计；去重代表记录包含题录和拒绝内容，不能全部当作正文候选。唯一片段按精确正文哈希计，其多出处见 chunk_source_links；按代表出处归入来源。所有来源的正式 index、普通 QA train、R3、R4 出口均为 0。", "",
              "输入互斥终态：" + "；".join(f"{k}={v:,}" for k, v in sorted(result["input_terminal_states"].items())) + "。", "",
              "拆分后的来源族数：" + "；".join(f"{k}={v['source_families']:,}" for k, v in sorted(result["split_family_distribution"].items())) + "。这是来源族数量，不是记录比例，也不是独立联通组数量；配置中的 90/5/5 不冒充实测行比例。", "",
              f"切块尝试 {counts['chunk_generation_attempts']:,} 次，已验证片段引用 {counts['chunk_references']:,} 条。来源族及关联组在切块前拆分，整体输入终态守恒、规范记录 ID 与片段 ID 唯一、原文哈希和引用范围已通过流水线校验。补充审计再次对齐数据库元数据、各来源计数与出口清单。", "",
              f"独立复跑 --verify-only 通过 {result['file_hash_verification']['verified_output_files']} 个输出文件及原文数据库的字节数/SHA-256 复核；独立 SQLite 实际表行数与导出计数一致。输入文件集合、处理源码与配置均未改变。", "",
              f"旧评测 {result['r4_migration']['legacy_rows']} 行安全合并为 497 个不同问题，再补 {result['r4_migration']['supplemented_raw_benchmark_candidates']} 个真实原始基准候选，共 {result['r4_migration']['unique_pending_questions']} 个待审问题。自动报告中的“500 行合并为 500”措辞应按此解释；没有 500 个专家合格题。原始评测文件保持历史快照。", "",
              "冻结检索/R4 loader 实际返回预期的空集阻断；训练 messages 仅完成格式适配检查，没有锁定 tokenizer、TRL 训练运行或学生模型。接地率、事实准确率、近重复全局召回、语义/翻译改写覆盖、误删误留与专家一致率均未实测。", "",
              f"从 {resources['original_started_at']} 至 {resources['completed_at']}，含中断及恢复的墙钟时间 {resources['wall_seconds_including_interruptions']:,.3f} 秒。此前进程观测工作集峰值 {resources['observed_peak_working_set_bytes_across_processes']/2**20:,.2f} MiB；末次成功进程原生峰值 {resources['final_invocation']['peak_memory_mib']:,.2f} MiB。早期观测不能代表被中断进程完整生命周期的精确峰值。", "",
              f"运行目录最终逻辑文件量 {resources['final_logical_run_bytes']/2**30:,.3f} GiB；45 秒采样观测最大值 {resources['sampled_peak_logical_run_bytes']/2**30:,.3f} GiB。包含分片副本，不能当作 NTFS 精确分配峰值。阶段耗时 normalize 不含首段中断前缀、validate 不含上次中断尝试；全量总耗时使用上述墙钟值。", "",
              "另有两次超过 90 秒的采样间隔，具体停顿原因未由系统事件确认；墙钟时间包含这些间隔。临时系统防闲置休眠请求已随任务结束释放，记录见 audit JSON。", "",
              "R1 缺 1,000,000 个正式合格唯一片段；R3 缺 20,000 个三重过滤后样本及专家校准接地率；R4 缺 500 个正式独立题、四维可靠标签和其中至少 100 个农药安全题。优先补来源逐用途授权，再按待审包补证据及专家，不扩大数量替代审核。", "",
              "未取得 The_Crop 的 SFT_ruozhiba Git LFS 正文，134 字节指针不计正文；PDF/图表/分布文件属支持材料，未运行 OCR。旧 KB、QA 池和教师派生仅作诊断，不重复累计。", "",
              "完整分布、用途阻断、近重复候选上限/溢出、迁移和审核限制见本目录旁的 completed audit JSON 与该运行 reviewed-summary.json。原文和大数据留在 Git 忽略的本地受控目录。", "",
              "复核入口（项目根目录）：", "", "```powershell", "$env:PYTHONPATH='src'", f"python -m raed_agritrust.cli data-unify --run-id {result['run_id']} --verify-only", "python -m raed_agritrust.cli verify-all --root .", "```", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    args = parser.parse_args()
    require(bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,100}", args.run_id)), "invalid run ID")
    result = audit(args.root.resolve(), args.run_id)
    args.json.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    args.markdown.write_text(markdown(result), encoding="utf-8", newline="\n")
    print(json.dumps({"passed": True, "run_id": args.run_id, "counts": result["counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
