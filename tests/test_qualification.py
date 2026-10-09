"""Qualification pipeline boundaries: supersede semantics, gate conjunctions,
import anti-spoofing, span validation, binding refusal.

Fixtures are synthetic and marked as such; nothing here touches the real
baseline snapshot. Synthetic review results never upgrade expert_verified.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from raed_agritrust import sources
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.qualification import binding as qbinding
from raed_agritrust.qualification import evidence as qevidence
from raed_agritrust.qualification import ledger as qledger
from raed_agritrust.qualification import packages as qpackages
from raed_agritrust.qualification import stages as qstages

REPO = Path(__file__).resolve().parents[1]


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def ledger_record(sid: str, *, status="quarantine", rights=None, evidence=None, **extra):
    record = {
        "source_id": sid, "status": status,
        "rights": rights or {p: "unknown" for p in sources.PURPOSES},
        "publisher": "t", "title": "t", "canonical_url": "https://example.org/" + sid,
        "retrieved_at": "2026-10-01", "document_type": "dataset",
        "authority_level": "official", "region": None,
        "contains_personal_data": False, "retention_rule": None,
        "permission_evidence_ref": evidence, "reviewer": None, "reviewed_at": None,
        "review_due_at": None, "rejection_reason": None,
    }
    record.update(extra)
    return record


class EffectiveLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        write_json(self.tmp / "a.json", {"schema_version": "1.0", "ledger_id": "a", "records": [
            ledger_record("s1"), ledger_record("s2")]})

    def test_unregistered_and_unmapped_block_everything(self):
        led = qledger.EffectiveLedger(self.tmp, ["a.json"], [])
        decision = led.decisions(["missing"])
        self.assertFalse(decision["purposes"]["download"]["eligible"])
        self.assertIn("source_unregistered:missing", decision["purposes"]["download"]["reason_codes"])
        decision = led.decisions([])
        self.assertIn("source_unmapped", decision["purposes"]["download"]["reason_codes"])

    def test_quarantine_status_blocks_even_explicit_rights(self):
        write_json(self.tmp / "b.json", {"schema_version": "1.0", "ledger_id": "b", "records": [
            ledger_record("s2", rights={"download": "yes", "index": "yes", "train": "yes",
                                        "distill": "yes", "redistribute": "yes",
                                        "external_teacher": "yes"}, evidence="b-ev.txt")]})
        (self.tmp / "b-ev.txt").write_text("evidence", encoding="utf-8")
        led = qledger.EffectiveLedger(self.tmp, ["b.json"], [])
        decision = led.decisions(["s2"])
        for purpose in sources.PURPOSES:
            self.assertFalse(decision["purposes"][purpose]["eligible"],
                             "rights_review status must block every purpose")
            self.assertIn("status_not_approved:s2", decision["purposes"][purpose]["reason_codes"])

    def test_baseline_conflict_blocks_until_superseded(self):
        write_json(self.tmp / "c1.json", {"schema_version": "1.0", "ledger_id": "c1", "records": [
            ledger_record("s3", rights={"download": "yes", "index": "unknown", "train": "unknown",
                                        "distill": "unknown", "redistribute": "unknown",
                                        "external_teacher": "unknown"}, evidence="c1.txt")]})
        write_json(self.tmp / "c2.json", {"schema_version": "1.0", "ledger_id": "c2", "records": [
            ledger_record("s3", rights={"download": "no", "index": "unknown", "train": "unknown",
                                        "distill": "unknown", "redistribute": "unknown",
                                        "external_teacher": "unknown"})]})
        led = qledger.EffectiveLedger(self.tmp, ["c1.json", "c2.json"], [])
        decision = led.decisions(["s3"])
        self.assertFalse(decision["purposes"]["download"]["eligible"])
        self.assertTrue(any(r.startswith("baseline versions disagree") or r.startswith("source_ledger_conflict")
                            for r in decision["purposes"]["download"]["reason_codes"]),
                        decision["purposes"]["download"]["reason_codes"])

    def test_supersede_requires_evidence_and_human_flag(self):
        write_json(self.tmp / "base.json", {"schema_version": "1.0", "ledger_id": "base", "records": [
            ledger_record("s4")]})
        qual = {"schema_version": "1.0", "ledger_id": "q", "records": [
            ledger_record("s4", status="rights_review", evidence="q-ev.txt",
                          supersedes=["base.json#base"], human_approval_required=True,
                          reviewer="automated-ai-research:test", reviewed_at="2026-10-09")]}
        write_json(self.tmp / "q.json", qual)
        (self.tmp / "q-ev.txt").write_text("quotes", encoding="utf-8")
        led = qledger.EffectiveLedger(self.tmp, ["base.json"], ["q.json"])
        record = led.effective_record("s4")
        self.assertEqual(record["status"], "rights_review")
        with self.assertRaises(ValueError):
            bad = json.loads(json.dumps(qual))
            bad["records"][0]["supersedes"] = []
            write_json(self.tmp / "q2.json", bad)
            qledger.EffectiveLedger(self.tmp, ["base.json"], ["q2.json"])
        with self.assertRaises(ValueError):
            bad = json.loads(json.dumps(qual))
            bad["records"][0]["human_approval_required"] = False
            write_json(self.tmp / "q3.json", bad)
            qledger.EffectiveLedger(self.tmp, ["base.json"], ["q3.json"])
        with self.assertRaises(ValueError):
            bad = json.loads(json.dumps(qual))
            bad["records"][0]["permission_evidence_ref"] = "missing-file.txt"
            write_json(self.tmp / "q4.json", bad)
            qledger.EffectiveLedger(self.tmp, ["base.json"], ["q4.json"])


class PackageImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pkg_dir = self.tmp / "packages"
        self.pkg_dir.mkdir()
        obj = {"record_id": "r1", "question": "q", "answer": "a", "source_family": "f",
               "split": "train"}
        row = {"schema_version": qpackages.PACKAGE_SCHEMA, "queue": "qa_fact_evidence",
               "object_ref": "r1", "object_sha256": digest(obj),
               "object": obj, "known_conditions": [], "missing_fields": [],
               "evidence_refs": [], "rights_summary": {}, "signals": {}, "risk": "normal",
               "items_to_judge": ["answer_factual_correctness"], "reviewers": [],
               "reviews": [], "review_status": "pending", "agreement": "not_measured"}
        (self.pkg_dir / "qa_fact_evidence.jsonl").write_text(
            json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
        self.object_sha = row["object_sha256"]
        write_json(self.tmp / "roster.json", {"schema_version": "review-roster-v1",
                                              "synthetic_roster": False, "reviewers": [
            {"ref": "human-1", "kind": "human"}, {"ref": "human-2", "kind": "human"},
            {"ref": "bot", "kind": "synthetic"}]})

    def _review(self, rid="rev-1", ref="human-1", sha=None, verdicts=None):
        return {"review_id": rid, "reviewer_ref": ref, "reviewed_at": "2026-10-09",
                "queue": "qa_fact_evidence", "object_ref": "r1",
                "object_sha256": sha or self.object_sha,
                "protocol_version": "expert-review-protocol-v1",
                "verdicts": verdicts or {"quality": "quality_ok", "support": "supported",
                                         "safety": "answer"},
                "rationale": "ok", "evidence_refs": []}

    def test_unknown_reviewer_rejected(self):
        reviews = self.tmp / "r.jsonl"
        reviews.write_text(json.dumps(self._review(ref="ghost")) + "\n", encoding="utf-8")
        roster = qpackages.load_roster(self.tmp, self.tmp / "roster.json")
        with self.assertRaises(ValueError) as ctx:
            qpackages.import_reviews(self.pkg_dir, reviews, roster, [])
        self.assertIn("reviewer_ref not in roster", str(ctx.exception))

    def test_changed_object_hash_rejected(self):
        reviews = self.tmp / "r.jsonl"
        reviews.write_text(json.dumps(self._review(sha="0" * 64)) + "\n", encoding="utf-8")
        roster = qpackages.load_roster(self.tmp, self.tmp / "roster.json")
        with self.assertRaises(ValueError) as ctx:
            qpackages.import_reviews(self.pkg_dir, reviews, roster, [])
        self.assertIn("object_sha256 mismatch", str(ctx.exception))

    def test_empty_roster_blocks_import(self):
        write_json(self.tmp / "empty-roster.json", {"schema_version": "review-roster-v1",
                                                    "synthetic_roster": False, "reviewers": []})
        with self.assertRaises(ValueError):
            qpackages.load_roster(self.tmp, self.tmp / "empty-roster.json")

    def test_synthetic_reviews_never_upgrade(self):
        reviews = self.tmp / "r.jsonl"
        rows = [self._review(rid="b1", ref="bot"), self._review(rid="b2", ref="bot")]
        # distinct reviewer refs required; same synthetic ref twice still cannot
        # upgrade even if a second synthetic ref existed.
        reviews.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        roster = qpackages.load_roster(self.tmp, self.tmp / "roster.json")
        accepted = qpackages.import_reviews(self.pkg_dir, reviews, roster, [])
        self.assertEqual(qpackages.review_upgrades(accepted), {})
        write_json(self.tmp / "roster-syn.json", {"schema_version": "review-roster-v1",
                                                  "synthetic_roster": True, "reviewers": [
            {"ref": "bot1", "kind": "synthetic"}, {"ref": "bot2", "kind": "synthetic"}]})
        reviews2 = self.tmp / "r2.jsonl"
        rows2 = [self._review(rid="b1", ref="bot1"), self._review(rid="b2", ref="bot2")]
        reviews2.write_text("\n".join(json.dumps(r) for r in rows2) + "\n", encoding="utf-8")
        syn_roster = qpackages.load_roster(self.tmp, self.tmp / "roster-syn.json")
        accepted2 = qpackages.import_reviews(self.pkg_dir, reviews2, syn_roster, [])
        self.assertEqual(qpackages.review_upgrades(accepted2), {},
                         "synthetic roster must never upgrade expert_verified")

    def test_two_agreeing_human_reviews_upgrade(self):
        reviews = self.tmp / "r.jsonl"
        rows = [self._review(rid="h1", ref="human-1"), self._review(rid="h2", ref="human-2")]
        reviews.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        roster = qpackages.load_roster(self.tmp, self.tmp / "roster.json")
        accepted = qpackages.import_reviews(self.pkg_dir, reviews, roster, [])
        upgrades = qpackages.review_upgrades(accepted)
        self.assertIn("r1", upgrades)

    def test_disagreement_blocks_upgrade(self):
        reviews = self.tmp / "r.jsonl"
        v2 = {"quality": "quality_reject", "support": "insufficient_basis", "safety": "clarify"}
        rows = [self._review(rid="h1", ref="human-1"),
                self._review(rid="h2", ref="human-2", verdicts=v2)]
        reviews.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        roster = qpackages.load_roster(self.tmp, self.tmp / "roster.json")
        accepted = qpackages.import_reviews(self.pkg_dir, reviews, roster, [])
        self.assertEqual(qpackages.review_upgrades(accepted), {})


class EvidenceSpanTests(unittest.TestCase):
    def test_span_mismatch_rejected(self):
        text = "稻田追肥应在分蘖期进行，每亩施尿素10公斤。"
        fetch = lambda ref: (text, "v1")
        row = {"claim_id": "c1", "record_id": "r1", "claim_text": "每亩施尿素10公斤",
               "evidence": {"text_ref": "x", "doc_version": "v1", "char_start": 0,
                            "char_end": 5, "quote": "错误引文"},
               "support": "supported", "status": "traceable"}
        problems = qevidence.validate_claim_row(row, fetch)
        self.assertTrue(any("span" in p for p in problems))

    def test_verified_requires_reviews(self):
        text = "稻田追肥应在分蘖期进行。"
        fetch = lambda ref: (text, "v1")
        row = {"claim_id": "c1", "record_id": "r1", "claim_text": "分蘖期",
               "evidence": {"text_ref": "x", "doc_version": "v1",
                            "char_start": text.index("分蘖期"),
                            "char_end": text.index("分蘖期") + 3, "quote": "分蘖期"},
               "support": "supported", "status": "verified", "review_refs": []}
        problems = qevidence.validate_claim_row(row, fetch)
        self.assertTrue(any("review_refs" in p for p in problems))
        row["review_refs"] = ["real-review-1"]
        self.assertEqual(qevidence.validate_claim_row(row, fetch), [])


class BaselineBindingTests(unittest.TestCase):
    def test_binding_refuses_tampered_baseline(self):
        from raed_agritrust.data_pipeline.contract import file_hash, text_hash
        tmp = Path(tempfile.mkdtemp())
        base = tmp / "processed" / "run1"
        base.mkdir(parents=True)
        data = base / "review_package.jsonl"
        data.write_text('{"record_id": "x"}\n', encoding="utf-8")
        manifest = {"schema_version": "dataset-manifest-v1", "scope": "test",
                    "formal_counts": {}, "files": {"review_package": {
                        "path": "processed/run1/review_package.jsonl",
                        "bytes": data.stat().st_size, "sha256": file_hash(data),
                        "role": "quarantine"}}}
        write_json(base / "dataset_manifest.json", manifest)
        write_json(base / "run_manifest.json", {"status": "processing_completed_acceptance_blocked"})
        completed = {"dataset_manifest_sha256": file_hash(base / "dataset_manifest.json"),
                     "run_manifest_sha256": file_hash(base / "run_manifest.json"),
                     "scope": "test"}
        write_json(base / "COMPLETED", completed)
        cfg = {"baseline_run": {"run_id": "run1", "processed_root": "processed"}}
        binding = qbinding.check_baseline(tmp, cfg)
        self.assertEqual(binding["baseline_run"], "run1")
        self.assertEqual(binding["verified_inline_files"], ["processed/run1/review_package.jsonl"])
        data.write_text('{"record_id": "TAMPERED"}\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            qbinding.check_baseline(tmp, cfg)


class ConfigGateTests(unittest.TestCase):
    def test_config_gates_cannot_be_disabled(self):
        for mutation in (
            {"network": {"enabled": True, "teacher_calls": False, "external_embeddings": False,
                         "new_downloads": False}},
            {"gates": {"quality_expert_required_for": [], "evidence_verified_required_for":
                       ["index", "train", "distill"], "three_filters_for_distill": True}},
            {"gates": {"quality_expert_required_for": ["index", "train", "distill"],
                       "evidence_verified_required_for": ["index", "train", "distill"],
                       "three_filters_for_distill": False}},
            {"research": {"human_approval_required": False}},
        ):
            cfg = json.loads((REPO / "configs/data-qualification.json").read_text(encoding="utf-8"))
            for key, value in mutation.items():
                cfg[key] = value
                with self.subTest(mutation=key):
                    with self.assertRaises(ValueError):
                        qstages.check_config(cfg)

    def test_real_config_passes_gate_check(self):
        cfg = json.loads((REPO / "configs/data-qualification.json").read_text(encoding="utf-8"))
        qstages.check_config(cfg)


if __name__ == "__main__":
    unittest.main()
