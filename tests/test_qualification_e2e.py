"""End-to-end qualification run over a synthetic mini baseline.

Proves the full stage chain on a tiny fixture: binding verification, ledger
generation from research verdicts, record mapping, eligibility recomputation,
formal export with expected blocks, and the human-confirmation replay that
unblocks the download purpose after a reviewed v2 ledger supersedes the
machine-research version. All fixtures are synthetic.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import zlib
from pathlib import Path

from raed_agritrust import sources
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.qualification import eligibility as qelig
from raed_agritrust.qualification import ledger as qledger
from raed_agritrust.qualification import stages as qstages

REPO = Path(__file__).resolve().parents[1]
RID1 = "a" * 64
RID2 = "b" * 64


def _write(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, (dict, list)):
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    else:
        path.write_text(payload, encoding="utf-8")


def _jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def _baseline_purposes(sid: str) -> dict:
    out = {}
    for purpose in sources.PURPOSES:
        codes = ["status_not_approved:" + sid, "source_unmapped_or_ambiguous"]
        if purpose in ("index", "train", "distill"):
            codes += ["claims_support_pending", "quality_pending_expert"]
        if purpose == "distill":
            codes.append("three_filters_not_passed")
        out[purpose] = {"eligible": False, "reason_codes": sorted(set(codes))}
    return out


class QualificationEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="qual-e2e-"))
        root = self.tmp
        import subprocess
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "-C", str(root), "-c", "user.email=fixture@example.org",
                        "-c", "user.name=fixture", "commit", "--allow-empty", "-qm", "init"],
                       check=True, capture_output=True)
        base = root / "processed" / "syn-base"
        # Record store lives in the quarantine root, as in the real baseline layout;
        # the processed root holds only manifests and derived formal artifacts.
        qbase = root / "quarantine" / "syn-base"
        # Small quarantine JSONLs, hashed into the dataset manifest.
        qa_rows = [
            {"record_id": RID1, "source_family": "fam1", "split": "train",
             "question": "水稻纹枯病怎样防治？", "answer": " 用药需登记标签与剂量条件",
             "benchmark_or_eval_origin": False, "evidence_status": "traceable", "r3_eligible": False},
            {"record_id": RID2, "source_family": "fam2", "split": "test",
             "question": "玉米螟防治指标", "answer": " 见基准",
             "benchmark_or_eval_origin": True, "evidence_status": "traceable", "r3_eligible": False},
        ]
        _jsonl(qbase / "ordinary_qa_candidates.jsonl", qa_rows)
        _jsonl(qbase / "review_package.jsonl", [
            {"record": {"record_id": RID1, "source_id": "s-fix", "source_family": "fam1",
                        "split": "train", "record_type": "qa",
                        "content": {"question": "q", "answer": "a", "text": "t"},
                        "metadata": {"missing_fields": ["crop"]},
                        "original_text_ref": "sqlite:x#originals/h",
                        "quality": {"reason_codes": ["candidate_pending_factual_review"],
                                    "rule_signals": {"high_risk": False}},
                        "row_sha256": "c" * 64},
             "stratum": ["FixDS", "content_candidate", "candidate_pending_factual_review", "zh", 0],
             "population": 1, "sample_count": 1, "inclusion_probability": 1.0,
             "selection_hash": "0" * 64, "reviewers": [], "review_decisions": [],
             "agreement": "not_measured"}])
        _jsonl(qbase / "r4_candidates.jsonl", [
            {"item_id": "r4-1", "question": "q", "context": None, "gold_evidence": [],
             "gold_answer": "a", "labels": [], "expert_basis": None,
             "expert_basis_source": "teacher_pending_expert", "answerable": None,
             "answerable_source": None, "source_family": None, "paraphrase_cluster_id": None,
             "split": "test", "pesticide_safety": None, "pesticide_case": None,
             "generation": None, "review_status": "pending",
             "reason_codes": ["expert_signoff_pending"]}])
        _jsonl(qbase / "needs_review.jsonl", [
            {"record_id": RID2, "source": "FixDS", "terminal_state": "needs_review",
             "reason_codes": ["template_like"], "canonical_ref": "sqlite:x#originals/h2"}])
        _jsonl(qbase / "blocked_purpose.jsonl", [
            {"record_id": RID1, "purposes": _baseline_purposes("s-fix")},
            {"record_id": RID2, "purposes": _baseline_purposes("s-fix")}])
        # Minimal read-only state database for the record mapping.
        db_path = qbase / "state.sqlite"
        db = sqlite3.connect(db_path)
        db.executescript("""
            CREATE TABLE records(rid TEXT PRIMARY KEY, source TEXT NOT NULL, family TEXT NOT NULL,
              exact_key TEXT NOT NULL, state TEXT NOT NULL, benchmark INTEGER NOT NULL,
              risk INTEGER NOT NULL, payload BLOB NOT NULL);
            CREATE TABLE links(locator_key TEXT PRIMARY KEY,rid TEXT,source TEXT NOT NULL,
              state TEXT NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE split_groups(family TEXT PRIMARY KEY,group_id TEXT,split TEXT,benchmark INTEGER);
            CREATE TABLE exact_groups(key TEXT PRIMARY KEY,representative TEXT NOT NULL);
            CREATE TABLE chunks(text_hash TEXT PRIMARY KEY,chunk_id TEXT NOT NULL,payload TEXT NOT NULL,formal_index INTEGER NOT NULL);
        """)
        for rid, state in ((RID1, "content_candidate"), (RID2, "metadata_only")):
            payload = zlib.compress(json.dumps({
                "record_id": rid, "source_id": "s-fix", "source_family": "fam1",
                "record_type": "qa", "split": "train",
                "content": {"text": "t", "question": "q", "answer": "a"},
                "metadata": {}, "quality": {"reason_codes": [], "rule_signals": {}},
                "dedup": {"exact_group": "k", "near_group": None, "representative": None}}).encode())
            db.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)",
                       (rid, "FixDS", "fam1", "k", state, 0, 0, payload))
            db.execute("INSERT INTO links VALUES(?,?,?,?,?)",
                       ("loc-" + rid, rid, "FixDS", state, json.dumps({"path": "x", "position": 0})))
        db.execute("INSERT INTO split_groups VALUES('fam1','g1','train',0)")
        db.execute("INSERT INTO exact_groups VALUES('k',?)", (RID1,))
        db.commit()
        db.close()
        # Dataset manifest + run manifest + COMPLETED with real hashes.
        files = {}
        for name in ("ordinary_qa_candidates.jsonl", "review_package.jsonl", "r4_candidates.jsonl",
                     "needs_review.jsonl", "blocked_purpose.jsonl", "state.sqlite"):
            path = qbase / name
            files[name] = {"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size,
                           "sha256": file_hash(path),
                           "role": "quarantine_originals_and_state" if name.endswith("sqlite") else "quarantine"}
        _write(base / "dataset_manifest.json", {"schema_version": "dataset-manifest-v1",
                                                "scope": "synthetic", "formal_counts": {}, "files": files})
        _write(base / "run_manifest.json", {"status": "processing_completed_acceptance_blocked"})
        _write(base / "COMPLETED", {"dataset_manifest_sha256": file_hash(base / "dataset_manifest.json"),
                                    "run_manifest_sha256": file_hash(base / "run_manifest.json"),
                                    "scope": "synthetic"})
        # Baseline ledger (quarantine) + machine research verdict file.
        _write(root / "data/manifests/sources.fix.json", {
            "schema_version": "1.0", "ledger_id": "sources.fix", "records": [{
                "source_id": "s-fix", "status": "quarantine",
                "rights": {p: "unknown" for p in sources.PURPOSES},
                "publisher": "FixPub", "title": "Fixture dataset",
                "canonical_url": "https://example.org/s-fix", "retrieved_at": "2026-10-01",
                "document_type": "dataset", "authority_level": "official", "region": None,
                "contains_personal_data": False, "retention_rule": None,
                "permission_evidence_ref": None, "reviewer": None, "reviewed_at": None,
                "review_due_at": None, "rejection_reason": None}]})
        _write(root / "interim/qual-research/brief.json", {
            "schema_version": "qualification-rights-brief-v1", "created_at": "2026-10-09",
            "total": 1, "sources": [{
                "source_id": "s-fix", "host": "example.org", "url": "https://example.org/s-fix",
                "title": "Fixture dataset", "publisher": "FixPub", "region": None,
                "doc_type": "dataset", "authority": "official",
                "ledger_refs": ["data/manifests/sources.fix.json"], "ledger_statuses": ["quarantine"],
                "existing_evidence_ref": None, "notes": "synthetic", "rights_concern": None,
                "group": "G99-test"}]})
        _write(root / "interim/qual-research/G99-test.json", {
            "schema_version": "rights-research-v1", "group": "G99-test",
            "researcher": "automated-ai-research:claude(workflow-agent)", "researched_at": "2026-10-09",
            "sources": [{"source_id": "s-fix", "canonical_url_checked": ["https://example.org/s-fix"],
                         "rights_holder": "FixPub", "license_name": "CC-BY-4.0", "license_url": None,
                         "material_scope": "数据集全部内容",
                         "verdicts": {"download": "yes", "index": "unknown", "train": "unknown",
                                      "distill": "unknown", "redistribute": "unknown",
                                      "external_teacher": "unknown"},
                         "evidence": [{"url": "https://example.org/s-fix/license",
                                       "quote": "This dataset is licensed under CC-BY-4.0.",
                                       "note": "声明页"}],
                         "rationale": "许可证页声明 CC-BY-4.0；其余用途未声明保持 unknown。",
                         "open_questions": ["需人工确认许可证页真实性"],
                         "confidence": "high", "reachability": "reached"}],
            "summary": "synthetic", "failed": []})
        _write(root / "data/eval/evaluation_set.jsonl", '{"legacy": "row"}\n')
        self.cfg = {
            "schema_version": "1.0", "review_version": "rv1", "review_cutoff_date": "2026-10-09",
            "baseline_run": {"run_id": "syn-base", "processed_root": "processed",
                             "quarantine_root": "quarantine", "interim_root": "interim"},
            "dataset_urls": {"FixDS": "https://example.org/s-fix"},
            "research": {"brief": "interim/qual-research/brief.json",
                         "dir": "interim/qual-research",
                         "researcher_identity": "automated-ai-research:test",
                         "human_approval_required": True},
            "gates": {"quality_expert_required_for": ["index", "train", "distill"],
                      "evidence_verified_required_for": ["index", "train", "distill"],
                      "three_filters_for_distill": True,
                      "benchmark_excluded_from": ["index", "train", "distill"],
                      "teacher_env_gate": "RAED_TEACHER_ENABLED",
                      "unknown_rights_stay_quarantine": True},
            "evidence_pilot": {"max_records": 0},
            "packages": {"sample_caps": {"qa_fact_evidence": 5, "pesticide_safety": 5,
                                         "quality_recheck": 5},
                         "review_protocol": "expert-review-protocol-v1",
                         "double_review_for": ["pesticide_safety", "r4_dimensions"],
                         "synthetic_import_never_upgrades": True},
            "eligibility": {}, "export": {"processed_root": "out/processed",
                                          "formal_layout": ["corpus"]},
            "training_view": {"framework": "trl"},
            "network": {"enabled": False, "teacher_calls": False, "external_embeddings": False,
                        "new_downloads": False},
            "execution": {"export_shard_rows": 5, "sqlite_cache_mib": 32,
                          "min_free_disk_gib": 0, "max_process_memory_mib": 4096},
        }
        _write(root / "configs/qual-syn.json", self.cfg)
        self.cfg_path = root / "configs/qual-syn.json"
        self.run_id = "qual-e2e"

    def test_full_run_and_human_confirmation_replay(self):
        results = qstages.run(self.tmp, self.cfg_path, self.run_id, stage="all")
        ledger_rel = results["rights"]["ledger_file"]
        self.assertTrue((self.tmp / ledger_rel).exists())
        payload = json.loads((self.tmp / ledger_rel).read_text(encoding="utf-8"))
        self.assertEqual([i for i in sources.validate_ledger(payload) if i.severity == "error"], [])
        record = payload["records"][0]
        self.assertEqual(record["status"], "rights_review")
        self.assertTrue(record["human_approval_required"])
        # Mapping fixed: FixDS -> s-fix.
        self.assertEqual(results["inventory"]["record_mapping"]["dataset_mapping"]["FixDS"], "s-fix")
        # Eligibility: rights reasons recomputed, still nothing eligible.
        elig = results["eligibility"]
        self.assertEqual(elig["rows"], 2)
        self.assertEqual(elig["records_with_any_eligible_purpose"], 0)
        sidecar = list((self.tmp / "data/interim/qualification" / self.run_id / "eligibility")
                       .glob("eligibility-sidecar*.jsonl"))
        self.assertTrue(sidecar)
        first = json.loads(sidecar[0].read_text(encoding="utf-8").splitlines()[0])
        self.assertIn("status_not_approved:s-fix", first["purposes"]["download"]["reason_codes"])
        self.assertNotIn("source_unmapped_or_ambiguous", first["purposes"]["download"]["reason_codes"])
        self.assertIn("quality_pending_expert", first["purposes"]["train"]["reason_codes"])
        # Formal exports empty with expected blocks.
        manifest = json.loads((self.tmp / "out/processed" / self.run_id /
                               "qualification_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["formal_counts"].values()), {0})
        for name in ("retrieval-eval-v1", "r4-evalset-v1"):
            self.assertFalse(manifest["consumer_checks"][name]["passed"])
            self.assertTrue(manifest["consumer_checks"][name]["expected_block"])
        self.assertTrue((self.tmp / "docs/research/qualification" / self.run_id /
                         "readiness-report.json").exists())

        # Human confirmation replay: a reviewed v2 ledger unblocks download only.
        v1 = json.loads((self.tmp / ledger_rel).read_text(encoding="utf-8"))
        v1_ref = f"{ledger_rel}#{v1['ledger_id']}"
        v2_dir = self.tmp / "data/manifests/qual-e2e-confirmed"
        _write(v2_dir / "sources.confirmed.json", {
            "schema_version": "1.0", "ledger_id": "sources.confirmed",
            "review_mode": "human_confirmed",
            "records": [{
                "source_id": "s-fix", "status": "approved",
                "rights": {"download": "yes", "index": "unknown", "train": "unknown",
                           "distill": "unknown", "redistribute": "unknown",
                           "external_teacher": "unknown"},
                "publisher": "FixPub", "title": "Fixture dataset",
                "canonical_url": "https://example.org/s-fix", "retrieved_at": "2026-10-01",
                "document_type": "dataset", "authority_level": "official", "region": None,
                "contains_personal_data": False, "retention_rule": None,
                "permission_evidence_ref": ledger_rel,
                "reviewer": "human-rights-reviewer-1", "reviewed_at": "2026-10-09",
                "review_due_at": "2027-10-09", "rejection_reason": None,
                "supersedes": [v1_ref], "human_approval_required": False}]})
        ledger2 = qledger.EffectiveLedger(self.tmp, ["data/manifests/sources.fix.json"],
                                          [(v2_dir / "sources.confirmed.json").relative_to(self.tmp).as_posix()])
        decision = ledger2.decisions(["s-fix"])
        self.assertTrue(decision["purposes"]["download"]["eligible"])
        self.assertFalse(decision["purposes"]["train"]["eligible"])
        cfg = dict(self.cfg)
        cfg["review_version"] = "rv2"
        result2 = qelig.run(self.tmp, cfg, self.tmp / "quarantine/syn-base",
                            self.tmp / "data/interim/qualification" / self.run_id / "recmap.sqlite",
                            ledger2, self.tmp / "data/interim/qualification" / self.run_id / "eligibility-rv2")
        self.assertEqual(result2["records_with_any_eligible_purpose"], 2)
        parts = sorted((self.tmp / "data/interim/qualification" / self.run_id / "eligibility-rv2")
                       .glob("eligibility-sidecar*.jsonl"))
        rows = [json.loads(line) for line in parts[0].read_text(encoding="utf-8").splitlines()]
        download = [r["purposes"]["download"] for r in rows]
        self.assertTrue(all(d["eligible"] for d in download))
        train = [r["purposes"]["train"] for r in rows]
        self.assertTrue(all(not t["eligible"] for t in train))
        self.assertTrue(all("quality_pending_expert" in t["reason_codes"] for t in train))


if __name__ == "__main__":
    unittest.main()
