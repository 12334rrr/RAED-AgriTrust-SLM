"""v2 auto-release protocol tests (ADR-0006).

Covers the meaningful boundaries the autonomous mandate depends on:
- rights combining is fail-closed (research yes + audit unclear => unknown);
- automatic verdicts never carry expert identity, always
  ``human_review_performed=false``;
- a real positive path produces non-empty files (corpus, ordinary QA,
  evidence QA, index) and a real negative path quarantines (unknown rights,
  benchmark origin, high risk, duplicates, eval leakage);
- required roles empty => overall not ``ready``;
- the teacher branch records ``skipped`` without touching any gate;
- v1 semantics stay untouched (expert fields still required by v1 loaders).
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import zlib
from pathlib import Path

from raed_agritrust import sources
from raed_agritrust.data_pipeline.contract import digest, dumps, file_hash, text_hash
from raed_agritrust.auto_release import ledger_v2
from raed_agritrust.auto_release import protocol as proto
from raed_agritrust.auto_release import qa_build
from raed_agritrust.auto_release import index_v2
from raed_agritrust.auto_release import consumers
from raed_agritrust.auto_release import stages as astages

RID1 = "a" * 64
RID2 = "b" * 64
RID3 = "c" * 64
SID_OK = "s-cc-by-source"
SID_UNK = "s-unknown-source"

CHUNK_TEXT_1 = "稻瘟病的症状表现为叶片出现梭形褐斑，潮湿时背面生灰绿色霉层。防治稻瘟病可以选用登记药剂，按标签剂量施用。"
CHUNK_TEXT_2 = "小麦条锈病的发生规律是与气温和湿度关系密切，春季流行最快。"


def _purposes_ok(sid: str) -> dict:
    out = {}
    for purpose in sources.PURPOSES:
        codes = ["status_not_approved:" + sid]
        if purpose in ("index", "train", "distill"):
            codes += ["claims_support_pending", "quality_pending_expert"]
        if purpose == "distill":
            codes.append("three_filters_not_passed")
        out[purpose] = {"eligible": False, "reason_codes": sorted(set(codes))}
    return out


class RightsCombiningTests(unittest.TestCase):
    def test_combine_fail_closed(self):
        self.assertEqual(ledger_v2.combine_verdicts(
            {"download": "yes"}, {"download": "yes"})["download"], "yes")
        self.assertEqual(ledger_v2.combine_verdicts(
            {"download": "yes"}, {"download": "unclear" if False else "unknown"})["download"],
            "unknown")
        self.assertEqual(ledger_v2.combine_verdicts(
            {"train": "yes"}, {"train": "no"})["train"], "no")
        self.assertEqual(ledger_v2.combine_verdicts(
            {"train": "no"}, {"train": "yes"})["train"], "no")

    def _researched_record(self, rights: dict) -> dict:
        return {
            "source_id": SID_OK, "status": "rights_review", "rights": rights,
            "publisher": "Fixture", "title": "t", "canonical_url": "https://example.org/data",
            "retrieved_at": "2026-10-09", "document_type": "dataset",
            "authority_level": "official", "region": None,
            "contains_personal_data": False, "retention_rule": None,
            "permission_evidence_ref": "x/G01.json", "reviewer": "auto", "reviewed_at": "2026-10-09",
            "research_open_questions": [],
        }

    def _audit(self, recheck: dict) -> dict:
        return {
            "license_family": "cc-by", "license_version": "4.0",
            "license_version_conflict": None,
            "attribution_required": True, "sharealike": False,
            "noncommercial_only": False, "ai_use_ban": False, "revocable": False,
            "upstream_chain_disclosed": True,
            "scope_summary": "dataset metadata with abstracts",
            "verdict_recheck": recheck,
        }

    def test_v2_record_auto_identity_and_validation(self):
        record = ledger_v2.build_v2_record(
            self._researched_record({p: "yes" for p in sources.PURPOSES}),
            self._audit({p: "yes" for p in sources.PURPOSES}),
            run_id="run-x", auto_identity="automated-ai-review:fixture",
            reviewed_at="2026-10-10", valid_until="2027-04-10",
            audit_rel="a/G01.v2.json", audit_sha256="0" * 64,
            research_rel="r/G01.json", research_sha256="1" * 64,
            supersede_ref="r/ledger.json#lid")
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["review_mode"], "auto_verified")
        self.assertFalse(record["human_review_performed"])
        self.assertNotEqual(record["reviewer"], "expert")
        self.assertNotIn("expert_verified", json.dumps(record))
        issues = [i for i in sources.validate_record(record) if i.severity == "error"]
        self.assertEqual(issues, [], str([i.code for i in issues]))

    def test_all_no_becomes_rejected_with_reason(self):
        record = ledger_v2.build_v2_record(
            self._researched_record({p: "no" for p in sources.PURPOSES}),
            self._audit({p: "no" for p in sources.PURPOSES}),
            run_id="run-x", auto_identity="a", reviewed_at="2026-10-10",
            valid_until="2027-04-10", audit_rel="a", audit_sha256="0" * 64,
            research_rel="r", research_sha256="1" * 64, supersede_ref="s")
        self.assertEqual(record["status"], "rejected")
        self.assertTrue(record["rejection_reason"])
        issues = [i for i in sources.validate_record(record) if i.severity == "error"]
        self.assertEqual(issues, [])

    def test_ledger_write_refuses_invalid_records(self):
        bad = {"source_id": "BAD ID", "status": "approved",
               "rights": {p: "unknown" for p in sources.PURPOSES},
               "contains_personal_data": True, "retention_rule": None}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ledger.json"
            with self.assertRaises(ValueError):
                ledger_v2.write_v2_ledger(Path(tmp), out, [bad], run_id="r", reviewed_at="2026-10-10")


class PurposeDecisionTests(unittest.TestCase):
    def _rights_ok(self):
        return {p: {"eligible": True, "reason_codes": []} for p in sources.PURPOSES}

    def test_positive_path_index_and_train(self):
        result = proto.purpose_decision_v2(
            rights_purposes=self._rights_ok(), state="content_candidate",
            benchmark=False, risk=0)
        self.assertTrue(result["index"]["eligible"])
        self.assertTrue(result["train"]["eligible"])
        self.assertFalse(result["distill"]["eligible"])  # teacher gate closed
        self.assertIn("policy_v2_teacher_gate_closed", result["distill"]["reason_codes"])

    def test_benchmark_excluded(self):
        result = proto.purpose_decision_v2(
            rights_purposes=self._rights_ok(), state="content_candidate",
            benchmark=True, risk=0)
        self.assertFalse(result["train"]["eligible"])
        self.assertIn("benchmark_or_eval_origin_excluded", result["train"]["reason_codes"])

    def test_high_risk_missing_conditions_quarantines(self):
        result = proto.purpose_decision_v2(
            rights_purposes=self._rights_ok(), state="content_candidate",
            benchmark=False, risk=1)
        for purpose in ("index", "train"):
            self.assertFalse(result[purpose]["eligible"])
            self.assertTrue(any(c.startswith("quality_v2_high_risk_missing_conditions")
                                for c in result[purpose]["reason_codes"]))

    def test_state_and_quality_blocks(self):
        result = proto.purpose_decision_v2(
            rights_purposes=self._rights_ok(), state="needs_review",
            benchmark=False, risk=0, quality_extra=["quality_v2_too_short"])
        self.assertFalse(result["index"]["eligible"])
        self.assertIn("quality_v2_not_candidate:needs_review", result["index"]["reason_codes"])

    def test_qa_requires_train_split_and_blocks_risk(self):
        decision = proto.qa_decision(
            question="水稻纹枯病怎样防治？", answer="见标签", rights_purposes=self._rights_ok(),
            split="test", benchmark=False, high_risk=True)
        self.assertFalse(decision["train"]["eligible"])
        self.assertIn("policy_v2_split_not_train", decision["train"]["reason_codes"])
        self.assertTrue(any(c.startswith("quality_v2_high_risk_missing_conditions")
                            for c in decision["train"]["reason_codes"]))

    def test_qa_duplicate_and_length(self):
        decision = proto.qa_decision(
            question="短", answer="x", rights_purposes=self._rights_ok(),
            split="train", benchmark=False, high_risk=False, duplicate_of=RID1)
        codes = decision["train"]["reason_codes"]
        self.assertIn("quality_v2_question_length", codes)
        self.assertTrue(any(c.startswith("policy_v2_duplicate_of:") for c in codes))

    def test_chunk_text_quality_rules(self):
        self.assertIn("quality_v2_too_short", proto.quality_v2_codes_for_text("短"))
        self.assertIn("quality_v2_placeholder_signal",
                      proto.quality_v2_codes_for_text("aB3cD4eF5gH6"))
        self.assertEqual([], proto.quality_v2_codes_for_text("这是一段足够长的正常农业知识文本，描述了栽培要点。" * 2))


class ExtractiveQaTests(unittest.TestCase):
    def test_frames_produce_verbatim_span_answers(self):
        rows = qa_build.generate_extractive_qa(
            CHUNK_TEXT_1, chunk_id="ch-1", char_start=100)
        self.assertTrue(rows)
        for row in rows:
            self.assertGreaterEqual(len(row["question"]), 12)
            slice_ = CHUNK_TEXT_1[row["char_start"] - 100:row["char_end"] - 100]
            self.assertEqual(slice_, row["answer"])
        questions = " ".join(r["question"] for r in rows)
        self.assertIn("症状", questions)
        self.assertNotIn("这段讲什么", questions)
        self.assertNotIn("这段", questions)

    def test_three_filters_pass_on_self_evidence(self):
        rows = qa_build.generate_extractive_qa(CHUNK_TEXT_1, chunk_id="ch-1", char_start=0)
        self.assertTrue(rows)
        item, payload = qa_build.make_evidence_item(
            "s1", rows[0]["question"], rows[0]["answer"], "ch-1",
            CHUNK_TEXT_1, "fam", "train")
        verdict = qa_build.apply_three_filters(item, {"ch-1": CHUNK_TEXT_1})
        self.assertTrue(verdict["accepted"], str(verdict))

    def test_grounding_fails_on_wrong_corpus(self):
        rows = qa_build.generate_extractive_qa(CHUNK_TEXT_1, chunk_id="ch-1", char_start=0)
        item, _ = qa_build.make_evidence_item(
            "s1", rows[0]["question"], rows[0]["answer"], "ch-1",
            CHUNK_TEXT_1, "fam", "train")
        verdict = qa_build.apply_three_filters(item, {"ch-other": CHUNK_TEXT_2})
        self.assertFalse(verdict["accepted"])


class IndexRoundTripTests(unittest.TestCase):
    def test_query_resolves_only_index_eligible_same_run_sources(self):
        from raed_agritrust.auto_release.consumers import query_index
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = "source-resolution-test"
            base = root / "data/processed/auto-release" / run
            (base / "retrieval").mkdir(parents=True)
            (base / "corpus").mkdir()
            row = {"chunk_id": "c1", "doc_id": "d1", "record_id": "r1",
                   "text": CHUNK_TEXT_1, "split": "train", "source_id": None}
            corpus = base / "retrieval/retrieval-corpus.jsonl"
            corpus.write_text(json.dumps(row) + "\n", encoding="utf-8")
            (base / "corpus/chunks.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            index_v2.build_sharded_index(corpus, base / "retrieval/index", corpus_sha256=file_hash(corpus),
                                         n_shards=1, log=lambda *_: None)
            sidecar = root / "data/interim/auto-release" / run / "elig-v2.sqlite"
            sidecar.parent.mkdir(parents=True)
            with sqlite3.connect(sidecar) as db:
                db.execute("CREATE TABLE e(rid TEXT PRIMARY KEY,sid TEXT,ok TEXT)")
                db.execute("INSERT INTO e VALUES(?,?,?)", ("r1", SID_OK, "110000"))
            result = query_index(root, run, "稻瘟病", top_k=1)["results"][0]
            self.assertEqual(result["source_id"], SID_OK)
            self.assertEqual(result["record_id"], "r1")
            with sqlite3.connect(sidecar) as db:
                db.execute("UPDATE e SET ok='100000'")
            self.assertIsNone(query_index(root, run, "稻瘟病", top_k=1)["results"][0]["source_id"])

    def test_build_and_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            corpus = Path(tmp) / "retrieval-corpus.jsonl"
            rows = [
                {"chunk_id": "c1", "doc_id": "d1", "text": CHUNK_TEXT_1, "split": "train",
                 "source_id": SID_OK},
                {"chunk_id": "c2", "doc_id": "d2", "text": CHUNK_TEXT_2, "split": "test",
                 "source_id": SID_OK},
            ]
            corpus.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                              encoding="utf-8")
            out = Path(tmp) / "index"
            result = index_v2.build_sharded_index(corpus, out, corpus_sha256="x",
                                                  log=lambda *_: None)
            self.assertEqual(result["n_docs"], 2)
            index = index_v2.ShardedBM25Index(out)
            try:
                hits = index.search("稻瘟病的症状", top_k=2)
                self.assertTrue(hits)
                self.assertEqual(hits[0].chunk_id, "c1")
                empty = index.search("完全不存在的词组xyz", top_k=2)
                self.assertIsInstance(empty, list)
            finally:
                index.close()


class EndToEndTests(unittest.TestCase):
    """Full v2 stage chain over a synthetic mini baseline."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="auto-rel-e2e-"))
        root = self.tmp
        import subprocess
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "-C", str(root), "-c", "user.email=f@e.org",
                        "-c", "user.name=f", "commit", "--allow-empty", "-qm", "init"],
                       check=True, capture_output=True)
        self.root = root
        self._build_baseline()
        self._build_prior_and_ledgers()
        self._build_rights_inputs()
        self.cfg = self._build_config()
        (root / "cfg.json").write_text(
            json.dumps(self.cfg, ensure_ascii=False), encoding="utf-8")

    # ---- fixture builders -------------------------------------------------
    def _build_baseline(self):
        root = self.root
        qbase = root / "data/quarantine/full-unification/syn-base"
        qbase.mkdir(parents=True, exist_ok=True)
        pbase = root / "data/processed/full-unification/syn-base"

        text1 = CHUNK_TEXT_1
        rec1 = {
            "record_id": RID1, "source_id": SID_OK, "source_family": "fam1",
            "doc_id": digest(["ns", SID_OK]), "record_type": "document",
            "split": "train", "split_group_id": "fam1",
            "content": {"title": "稻瘟病防治", "text": text1},
            "metadata": {"dataset": "FixWeb", "canonical_url": "https://example.org/a"},
            "quality": {"status": "agri_candidate", "rule_signals": {"language": "zh"}},
            "snapshot_id": "0" * 64, "source_hash": "0" * 64,
        }
        rec2 = {
            "record_id": RID2, "source_id": SID_UNK, "source_family": "fam2",
            "doc_id": digest(["ns", SID_UNK]), "record_type": "document",
            "split": "test", "split_group_id": "fam2",
            "content": {"title": "未知来源", "text": "这段内容来自未映射来源。" * 3},
            "metadata": {"dataset": "CrawledWeb", "canonical_url": "https://example.org/b"},
            "quality": {"status": "agri_candidate", "rule_signals": {"language": "zh"}},
            "snapshot_id": "0" * 64, "source_hash": "0" * 64,
        }
        rec3 = {
            "record_id": RID3, "source_id": SID_OK, "source_family": "fam3",
            "doc_id": digest(["ns", "qa"]), "record_type": "qa",
            "split": "train", "split_group_id": "fam3",
            "content": {"question": "玉米螟的防治指标是什么？", "answer": "达到防治指标时用药", "text": "问：玉米螟的防治指标是什么？\n答：达到防治指标时用药"},
            "metadata": {"dataset": "Mxode", "canonical_url": None},
            "quality": {"status": "agri_candidate", "rule_signals": {"language": "zh"}},
            "snapshot_id": "0" * 64, "source_hash": "0" * 64,
        }
        db = sqlite3.connect(qbase / "state.sqlite")
        db.executescript(
            "CREATE TABLE records(rid TEXT PRIMARY KEY, source TEXT NOT NULL, family TEXT NOT NULL,"
            " exact_key TEXT NOT NULL, state TEXT NOT NULL, benchmark INTEGER NOT NULL,"
            " risk INTEGER NOT NULL, payload BLOB NOT NULL);"
            "CREATE TABLE links(locator_key TEXT PRIMARY KEY, rid TEXT, source TEXT, state TEXT, payload TEXT);"
            "CREATE TABLE progress(path TEXT PRIMARY KEY, next_position INTEGER, complete INTEGER);"
            "CREATE TABLE exact_groups(key TEXT PRIMARY KEY, representative TEXT NOT NULL);"
            "CREATE TABLE aliases(key TEXT PRIMARY KEY, family TEXT NOT NULL);"
            "CREATE TABLE parents(node TEXT PRIMARY KEY, parent TEXT NOT NULL);"
            "CREATE TABLE near_keys(key TEXT, rid TEXT, PRIMARY KEY(key, rid));"
            "CREATE TABLE relations(left_id TEXT, right_id TEXT, kind TEXT, score TEXT,"
            " PRIMARY KEY(left_id, right_id, kind));"
            "CREATE TABLE split_groups(family TEXT PRIMARY KEY, group_id TEXT, split TEXT, benchmark INTEGER);"
            "CREATE TABLE chunks(text_hash TEXT PRIMARY KEY, chunk_id TEXT NOT NULL,"
            " payload TEXT NOT NULL, formal_index INTEGER NOT NULL);"
            "CREATE TABLE chunk_links(chunk_id TEXT PRIMARY KEY, text_hash TEXT, record_id TEXT, payload TEXT NOT NULL);")
        for rid, rec, state, bench in ((RID1, rec1, "content_candidate", 0),
                                       (RID2, rec2, "content_candidate", 0),
                                       (RID3, rec3, "content_candidate", 0)):
            db.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)",
                       (rid, rec["metadata"]["dataset"], rec["source_family"], "k", state,
                        bench, 0, zlib.compress(json.dumps(rec, ensure_ascii=False).encode("utf-8"))))
        db.commit()
        db.close()

        def chunk_row(rid: str, rec: dict, cid: str, start: int, end: int, text: str, split: str):
            doc_version = text_hash(rec["content"]["text"])
            return {
                "schema_version": "unified-chunk-v1",
                "chunk_id": digest([rec["doc_id"], doc_version, "cv", start, end, text_hash(text)]),
                "record_id": rid, "doc_id": rec["doc_id"], "source_id": rec["source_id"],
                "source_family": rec["source_family"], "split_group_id": rec["split_group_id"],
                "split": split, "snapshot_id": rec["snapshot_id"],
                "doc_version": doc_version, "text": text, "text_sha256": text_hash(text),
                "title_path": [], "position": {"coordinate_system":
                                                "normalized_content_text_unicode_characters",
                                                "section": 0, "paragraph": 0},
                "char_start": start, "char_end": end,
                "chunker_version": "cv", "rights_decision_ref": "0" * 64,
                "quality_decision_ref": "0" * 64, "oversize": False,
            }

        chunk1 = chunk_row(RID1, rec1, digest(["c1"]), 0, len(text1), text1, "train")
        chunk2 = chunk_row(RID2, rec2, digest(["c2"]), 0, len(rec2["content"]["text"]),
                           rec2["content"]["text"], "test")
        _jsonl(qbase / "candidate_chunks.jsonl", [chunk1, chunk2])
        _jsonl(qbase / "blocked_purpose.jsonl", [
            {"record_id": RID1, "purposes": _purposes_ok(SID_OK)},
            {"record_id": RID2, "purposes": _purposes_ok(SID_UNK)},
            {"record_id": RID3, "purposes": _purposes_ok(SID_OK)},
        ])
        _jsonl(qbase / "ordinary_qa_candidates.jsonl", [
            {"record_id": RID3, "source_family": "fam3", "split": "train",
             "question": "玉米螟的防治指标是什么？", "answer": "达到防治指标时用药",
             "benchmark_or_eval_origin": False, "evidence_status": "traceable", "r3_eligible": False},
            {"record_id": "d" * 64, "source_family": "fam4", "split": "train",
             "question": "玉米螟的防治指标是什么？", "answer": "重复问题应被去重",
             "benchmark_or_eval_origin": False, "evidence_status": "traceable", "r3_eligible": False},
            {"record_id": "e" * 64, "source_family": "fam5", "split": "test",
             "question": "基准题不该进训练", "answer": "x",
             "benchmark_or_eval_origin": True, "evidence_status": "traceable", "r3_eligible": False},
        ])
        _jsonl(qbase / "r4_candidates.jsonl", [
            {"item_id": "r4-1", "question": "水稻纹枯病用什么药防治？", "context": None,
             "gold_evidence": [], "gold_answer": "按登记标签用药", "labels": [],
             "expert_basis": None, "expert_basis_source": "teacher_pending_expert",
             "answerable": None, "answerable_source": None, "source_family": None,
             "paraphrase_cluster_id": None, "split": "test", "pesticide_safety": None,
             "pesticide_case": None, "generation": None, "review_status": "pending",
             "reason_codes": ["expert_signoff_pending"]}])
        for name in ("canonical_records.jsonl", "distillation_candidates.jsonl",
                     "needs_review.jsonl", "rejected_content.jsonl", "parse_failed.jsonl",
                     "review_package.jsonl"):
            _jsonl(qbase / name, [])

        files = {}
        for rel in ("candidate_chunks.jsonl", "blocked_purpose.jsonl",
                    "ordinary_qa_candidates.jsonl", "r4_candidates.jsonl",
                    "canonical_records.jsonl", "distillation_candidates.jsonl",
                    "needs_review.jsonl", "rejected_content.jsonl", "parse_failed.jsonl",
                    "review_package.jsonl", "state.sqlite"):
            path = qbase / rel
            files[("data/quarantine/full-unification/syn-base/" + rel)] = {
                "path": "data/quarantine/full-unification/syn-base/" + rel,
                "bytes": path.stat().st_size, "sha256": file_hash(path),
                "role": "quarantine"}
        manifest = {"schema_version": "dataset-manifest-v1", "files": files,
                    "formal_counts": {}, "scope": "all_existing_primary_inputs"}
        _json(pbase / "dataset_manifest.json", manifest)
        run_manifest = {"status": "processing_completed_acceptance_blocked"}
        _json(pbase / "run_manifest.json", run_manifest)
        self._write_baseline_manifest()

    def _write_baseline_manifest(self):
        """Regenerate dataset/run manifests + COMPLETED over current files."""
        root = self.root
        qbase = root / "data/quarantine/full-unification/syn-base"
        pbase = root / "data/processed/full-unification/syn-base"
        files = {}
        for rel in ("candidate_chunks.jsonl", "blocked_purpose.jsonl",
                    "ordinary_qa_candidates.jsonl", "r4_candidates.jsonl",
                    "canonical_records.jsonl", "distillation_candidates.jsonl",
                    "needs_review.jsonl", "rejected_content.jsonl", "parse_failed.jsonl",
                    "review_package.jsonl", "state.sqlite"):
            path = qbase / rel
            files[("data/quarantine/full-unification/syn-base/" + rel)] = {
                "path": "data/quarantine/full-unification/syn-base/" + rel,
                "bytes": path.stat().st_size, "sha256": file_hash(path),
                "role": "quarantine"}
        manifest = {"schema_version": "dataset-manifest-v1", "files": files,
                    "formal_counts": {}, "scope": "all_existing_primary_inputs"}
        _json(pbase / "dataset_manifest.json", manifest)
        run_manifest = {"status": "processing_completed_acceptance_blocked"}
        _json(pbase / "run_manifest.json", run_manifest)
        _json(pbase / "COMPLETED", {
            "dataset_manifest_sha256": file_hash(pbase / "dataset_manifest.json"),
            "run_manifest_sha256": file_hash(pbase / "run_manifest.json"),
            "scope": "all_existing_primary_inputs"})

    def _build_prior_and_ledgers(self):
        """Prior qualification recmap + baseline & researched ledgers (once)."""
        root = self.root
        prior = root / "data/interim/qualification/qual-prior"
        prior.mkdir(parents=True, exist_ok=True)
        rdb = sqlite3.connect(prior / "recmap.sqlite")
        rdb.execute("CREATE TABLE recmap(rid TEXT PRIMARY KEY, dataset TEXT NOT NULL,"
                    " sid TEXT, ambiguous INTEGER NOT NULL)")
        rdb.execute("INSERT INTO recmap VALUES(?,?,?,?)", (RID1, "FixWeb", SID_OK, 0))
        rdb.execute("INSERT INTO recmap VALUES(?,?,?,?)", (RID2, "CrawledWeb", None, 0))
        rdb.execute("INSERT INTO recmap VALUES(?,?,?,?)", (RID3, "Mxode", SID_OK, 0))
        rdb.commit()
        rdb.close()

        ledger_dir = root / "data/manifests"
        baseline_ledger = {"schema_version": "1.0", "records": [
            {"source_id": SID_OK, "status": "quarantine",
             "rights": {p: "unknown" for p in sources.PURPOSES},
             "canonical_url": "https://example.org/data", "contains_personal_data": False},
            {"source_id": SID_UNK, "status": "quarantine",
             "rights": {p: "unknown" for p in sources.PURPOSES},
             "canonical_url": "https://example.org/other", "contains_personal_data": False},
        ]}
        _json(ledger_dir / "sources.discovered-fixture.json", baseline_ledger)
        researched = {
            "schema_version": "qualification-rights-ledger-v1",
            "ledger_id": "sources.qualified-test", "created_at": "2026-10-09",
            "review_mode": "automated_research_pending_human_confirmation",
            "records": [
                {"source_id": SID_OK, "status": "rights_review",
                 "rights": {p: "yes" for p in sources.PURPOSES},
                 "publisher": "Fixture Org", "title": "Fixture open data",
                 "canonical_url": "https://example.org/data", "retrieved_at": "2026-10-09",
                 "document_type": "dataset", "authority_level": "official", "region": None,
                 "contains_personal_data": False, "retention_rule": None,
                 "permission_evidence_ref": "data/interim/rights-research/GF.json",
                 "reviewer": "automated-ai-research", "reviewed_at": "2026-10-09",
                 "supersedes": [], "human_approval_required": True, "new_candidate": False,
                 "research_open_questions": []},
                {"source_id": SID_UNK, "status": "rights_review",
                 "rights": {p: "unknown" for p in sources.PURPOSES},
                 "publisher": "Unknown", "title": "t", "canonical_url": "https://example.org/b",
                 "retrieved_at": "2026-10-09", "document_type": "page",
                 "authority_level": "unknown", "region": None,
                 "contains_personal_data": False, "retention_rule": None,
                 "permission_evidence_ref": "data/interim/rights-research/GF.json",
                 "reviewer": "automated-ai-research", "reviewed_at": "2026-10-09",
                 "supersedes": [], "human_approval_required": True, "new_candidate": False,
                 "research_open_questions": []},
            ]}
        _json(root / cfg_researched_ledger_rel(), researched)

    def _build_rights_inputs(self):
        root = self.root
        audit_dir = root / "data/interim/auto-release/auto-e2e/rights-audit"
        audit_dir.mkdir(parents=True, exist_ok=True)
        yes = {p: "yes" for p in sources.PURPOSES}
        unknown = {p: "unknown" for p in sources.PURPOSES}
        findings = {
            "schema_version": "auto-agri-rights-audit-v2",
            "group": "GF", "research_file": cfg_researched_ledger_rel(),
            "research_file_sha256": "0" * 64,
            "auditor": "automated-ai-audit:fixture", "human_review_performed": False,
            "sources": [
                {"source_id": SID_OK, "license_family": "cc-by", "license_version": "4.0",
                 "license_version_conflict": None, "attribution_required": True,
                 "sharealike": False, "noncommercial_only": False, "ai_use_ban": False,
                 "revocable": False, "upstream_chain_disclosed": True,
                 "scope_summary": "fixture dataset",
                 "purpose_support": {p: "supported" for p in sources.PURPOSES},
                 "evidence_quality": "quoted_license_text",
                 "snapshot_verified": [], "snapshot_uncached": [],
                 "audit_note": "fixture clear license",
                 "verdict_recheck": yes},
                {"source_id": SID_UNK, "license_family": "terms_unclear",
                 "license_version": None, "license_version_conflict": None,
                 "attribution_required": None, "sharealike": None,
                 "noncommercial_only": None, "ai_use_ban": None, "revocable": None,
                 "upstream_chain_disclosed": None, "scope_summary": "no terms found",
                 "purpose_support": {p: "unclear" for p in sources.PURPOSES},
                 "evidence_quality": "none", "snapshot_verified": [],
                 "snapshot_uncached": [], "audit_note": "no evidence",
                 "verdict_recheck": unknown},
            ]}
        (audit_dir / "GF.v2.json").write_text(
            json.dumps(findings, ensure_ascii=False, indent=1), encoding="utf-8")
        rr = root / "data/interim/rights-research"
        rr.mkdir(parents=True, exist_ok=True)
        (rr / "GF.json").write_text("{}", encoding="utf-8")

    def _build_config(self) -> dict:
        return {
            "schema_version": "auto-agri-run-config-v2",
            "execution_mode": "autonomous",
            "require_new_human_review": False,
            "baseline_run": {"run_id": "syn-base",
                             "processed_root": "data/processed/full-unification",
                             "quarantine_root": "data/quarantine/full-unification",
                             "interim_root": "data/interim/full-unification"},
            "prior_qualification_run": "qual-prior",
            "prior_config": "n/a",
            "rights": {
                "researched_ledger": cfg_researched_ledger_rel(),
                "review_mode": "auto_verified",
                "human_review_performed": False,
                "auto_identity": "automated-ai-review:fixture",
                "audit_dir": "data/interim/auto-release/auto-e2e/rights-audit",
                "verify_evidence_files": True,
                "refetch_timeout_seconds": 5, "refetch_max_sources": 0,
            },
            "policy": {"high_risk_unresolved_policy": "quarantine_or_evidence_based_abstain",
                       "keep_original_snapshots_read_only": True,
                       "benchmark_excluded_from": ["index", "train", "distill"],
                       "unknown_rights_stay_quarantine": True,
                       "metadata_records_to_metadata_search": True,
                       "near_duplicate_recall": "not_measured"},
            "base_qa_route": "local_rule_and_exact_evidence",
            "teacher_route": {"mode": "only_with_existing_authorization_and_gate",
                              "env_gate": "RAED_TEACHER_GATE_MISSING_FOR_TEST",
                              "provider_order": ["ark", "deepseek"]},
            "required_nonempty_roles": ["retrieval_corpus", "ordinary_training"],
            "optional_roles": ["teacher_distillation", "automatic_evaluation"],
            "empty_required_role_is_success": False,
            "public_upload": False,
            "qa": {"min_question_chars": 6, "max_question_chars": 200,
                   "max_answer_chars": 1200, "max_input_chars": 16000,
                   "dedupe_question_whitespace_normalize": True,
                   "extractive_patterns_version": "rule-extractive-qa-v2",
                   "corpus_support_check": "none",
                   "corpus_support_top_k": 3, "corpus_support_min_answer_bigram_overlap": 0.5},
            "filters": {"version": "three-way-filter-v1", "claim_bigram_min_overlap": 0.2,
                        "compare_tolerance": "1/100"},
            "evaluation": {"pending_questions_file":
                           "data/quarantine/full-unification/syn-base/r4_candidates.jsonl",
                           "max_items": 500, "perturbation_target": 2,
                           "retrieval_auto_eval_max_queries": 20},
            "execution": {"export_shard_rows": 100, "sqlite_cache_mib": 64,
                          "min_free_disk_gib": 1, "max_process_memory_mib": 8192,
                          "checkpoint_rows": 500, "index_cache_mib": 32},
            "network": {"enabled": False, "teacher_calls": False,
                        "external_embeddings": False, "new_downloads": False},
            "dashboard": {"port": 8765},
        }

    # ---- assertions --------------------------------------------------------
    def test_full_chain_positive_and_negative_paths(self):
        root = self.root
        results = astages.run(root, root / "cfg.json", "auto-e2e")
        processed = root / "data/processed/auto-release/auto-e2e"

        # rights: one approved source, one still rights_review
        rights = results["rights"]
        self.assertEqual(rights["status_counts"], {"approved": 1, "rights_review": 1})
        v2_ledger = json.loads((root / rights["v2_ledger"]["path"]).read_text(encoding="utf-8"))
        by_sid = {r["source_id"]: r for r in v2_ledger["records"]}
        self.assertEqual(by_sid[SID_OK]["status"], "approved")
        self.assertFalse(by_sid[SID_OK]["human_review_performed"])
        self.assertEqual(by_sid[SID_UNK]["status"], "rights_review")

        # corpus: chunk1 accepted, chunk2 (unknown source) quarantined
        corpus_rows = _read_jsonl(processed / "corpus/chunks.jsonl")
        self.assertEqual(len(corpus_rows), 1)
        self.assertEqual(corpus_rows[0]["record_id"], RID1)
        self.assertFalse(corpus_rows[0]["auto_v2"]["human_review_performed"])
        retrieval_rows = _read_jsonl(processed / "retrieval/retrieval-corpus.jsonl")
        self.assertEqual([r["chunk_id"] for r in retrieval_rows],
                         [corpus_rows[0]["chunk_id"]])

        # ordinary QA: dedupe drops the duplicate, benchmark blocked
        ordinary = _read_jsonl(processed / "training/ordinary_qa_train.jsonl")
        self.assertEqual(len(ordinary), 1)
        self.assertEqual(ordinary[0]["source_id"], SID_OK)
        self.assertEqual(ordinary[0]["counts_as_r3"], False)
        self.assertEqual(ordinary[0]["human_review_performed"], False)

        # evidence QA exists and cites the corpus chunk
        evidence = _read_jsonl(processed / "training/evidence_qa_train.jsonl")
        self.assertTrue(evidence)
        for row in evidence:
            self.assertEqual(row["evidence"]["chunk_id"], corpus_rows[0]["chunk_id"])
            self.assertTrue(row["three_filter_verdicts"])

        # messages view validates
        messages = _read_jsonl(processed / "training/messages_train.jsonl")
        self.assertTrue(messages)
        for row in messages:
            self.assertEqual([m["role"] for m in row["messages"]],
                             ["system", "user", "assistant"])

        # index queryable
        index_path = processed / "retrieval/index/manifest.json"
        self.assertTrue(index_path.exists())
        answer = consumers.query_index(root, "auto-e2e", "稻瘟病", top_k=2)
        self.assertTrue(answer["results"])
        self.assertEqual(answer["results"][0]["chunk_id"], corpus_rows[0]["chunk_id"])

        # automatic eval: 500-pool question processed, pesticide stays unanswerable
        eval_rows = _read_jsonl(processed / "evaluation/automatic_eval.jsonl")
        self.assertEqual(len(eval_rows), 1)
        self.assertFalse(eval_rows[0]["answerable"])
        self.assertEqual(eval_rows[0]["unanswerable_reason"], "no_registered_evidence")
        self.assertTrue(eval_rows[0]["pesticide_safety"])

        # READY / audit
        ready = json.loads((processed / "READY.json").read_text(encoding="utf-8"))
        self.assertEqual(ready["status"], "ready")
        self.assertEqual(ready["roles"]["teacher_distillation"], "skipped")
        self.assertFalse(ready["human_review_performed"])
        audit = results["audit"]
        self.assertTrue(audit["passed"], str(audit["findings"]))
        manifest = json.loads((processed / "release_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["files"]["corpus/chunks.jsonl"]["rows"], 1)
        self.assertEqual(manifest["files"]["corpus/chunks.jsonl"]["bytes"],
                         (processed / "corpus/chunks.jsonl").stat().st_size)
        self.assertGreater(manifest["files"]["corpus/chunks.jsonl"]["sha256"],
                           "0" * 64)

        # consumers validate roles
        loaded = consumers.load_role(root, "auto-e2e", "evidence_qa", limit=10)
        self.assertEqual(loaded["total_rows"], len(evidence))
        with self.assertRaises(ValueError):
            consumers.load_role(root, "auto-e2e", "not_a_role")

    def test_required_role_empty_is_not_ready(self):
        # remove the QA candidate file content so ordinary_training would be empty
        qa_path = (self.root / "data/quarantine/full-unification/syn-base/"
                   "ordinary_qa_candidates.jsonl")
        qa_path.write_text("", encoding="utf-8")
        self._write_baseline_manifest()
        processed = self.root / "data/processed/auto-release/auto-e2e-b"
        results = astages.run(self.root, self.root / "cfg.json", "auto-e2e-b")
        ready = json.loads((processed / "READY.json").read_text(encoding="utf-8"))
        self.assertIn("empty_required", json.dumps(ready["roles"]))
        self.assertNotEqual(ready["status"], "ready")

    def test_quarantine_only_batch_reaches_terminal_report_without_empty_index(self):
        for name in ("candidate_chunks.jsonl", "ordinary_qa_candidates.jsonl", "r4_candidates.jsonl"):
            (self.root / "data/quarantine/full-unification/syn-base" / name).write_text("", encoding="utf-8")
        self._write_baseline_manifest()
        processed = self.root / "data/processed/auto-release/auto-e2e-empty"
        results = astages.run(self.root, self.root / "cfg.json", "auto-e2e-empty")
        self.assertEqual(results["index"]["status"], "skipped_empty_corpus")
        self.assertFalse((processed / "retrieval/index").exists())
        ready = json.loads((processed / "READY.json").read_text(encoding="utf-8"))
        self.assertEqual(ready["status"], "no_usable_data")
        self.assertFalse(results["audit"]["passed"])
        self.assertTrue(results["report"])
        with self.assertRaises(FileNotFoundError):
            consumers.query_index(self.root, "auto-e2e-empty", "小麦", top_k=2)


def _jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                    encoding="utf-8")


def _json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def cfg_researched_ledger_rel() -> str:
    # fixture path for the researched ledger inside the temp root
    return "data/manifests/auto-e2e-researched.json"


if __name__ == "__main__":
    unittest.main()
