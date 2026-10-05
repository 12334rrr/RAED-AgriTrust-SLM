"""Tests for the discovery-export to source-ledger converter."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts/build_source_ledger.py"


class BuildSourceLedgerTests(unittest.TestCase):
    def setUp(self):
        scratch = (REPO / ".cache/test-tmp").resolve()
        if not scratch.is_relative_to(REPO):
            raise ValueError("Test scratch directory must stay inside the repository")
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_script(self, payload, *, discovered_on="2026-10-06"):
        source = self.root / "discovery.json"
        source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        output = self.root / "ledger.json"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--input", str(source), "--output", str(output),
             "--discovered-on", discovered_on],
            capture_output=True, text=True, check=False,
        )
        return result, output

    def test_export_nested_under_result_is_accepted(self):
        payload = {"result": {"categories": [{"key": "k", "candidates": [
            {"title": "条例", "url": "https://example.test/a", "publisher": "p",
             "document_type": "regulation", "authority_level": "official",
             "notes": "n", "rights_concern": "c"},
        ]}]}}
        result, output = self.run_script(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        ledger = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger["records"]), 1)

    def test_every_record_is_quarantined_with_unknown_rights(self):
        candidates = [
            {"title": "t", "url": f"https://example.test/{n}", "publisher": "p",
             "document_type": "technical_guide", "authority_level": "official",
             "notes": "n", "rights_concern": "c"}
            for n in range(3)
        ]
        payload = {"categories": [{"key": "k", "candidates": candidates}]}
        result, output = self.run_script(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        ledger = json.loads(output.read_text(encoding="utf-8"))
        for record in ledger["records"]:
            self.assertEqual(record["status"], "quarantine")
            self.assertEqual(
                set(record["rights"].values()), {"unknown"},
                "discovery may never assert a right it has not verified",
            )
            self.assertTrue(record["discovery_stage_only"])

    def test_duplicate_urls_are_collapsed(self):
        payload = {"categories": [{"key": "k", "candidates": [
            {"title": "a", "url": "https://example.test/same", "publisher": "p",
             "document_type": "regulation", "authority_level": "official",
             "notes": "n", "rights_concern": "c"},
            {"title": "b", "url": "https://example.test/same", "publisher": "p",
             "document_type": "regulation", "authority_level": "official",
             "notes": "n", "rights_concern": "c"},
        ]}]}
        _, output = self.run_script(payload)
        ledger = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger["records"]), 1)

    def test_source_ids_are_stable_and_lowercase(self):
        payload = {"categories": [{"key": "k", "candidates": [
            {"title": "中文名", "url": "https://example.test/x", "publisher": "p",
             "document_type": "regulation", "authority_level": "official",
             "notes": "n", "rights_concern": "c"},
        ]}]}
        _, first = self.run_script(payload)
        _, second = self.run_script(payload)
        a = json.loads(first.read_text(encoding="utf-8"))["records"][0]["source_id"]
        b = json.loads(second.read_text(encoding="utf-8"))["records"][0]["source_id"]
        self.assertEqual(a, b)
        self.assertRegex(a, r"^disc-[0-9a-f]{16}$")

    def test_produced_ledger_passes_the_rights_gate(self):
        from raed_agritrust.sources import validate_ledger

        payload = {"categories": [{"key": "k", "candidates": [
            {"title": "条例", "url": "https://fgs.example.test/reg",
             "publisher": "p", "document_type": "regulation",
             "authority_level": "official", "notes": "n", "rights_concern": "c"},
            {"title": "通告", "url": "http://fgs.example.test/notice",
             "publisher": "p", "document_type": "registration_notice",
             "authority_level": "official", "notes": "n", "rights_concern": "c"},
        ]}]}
        _, output = self.run_script(payload)
        ledger = json.loads(output.read_text(encoding="utf-8"))
        errors = [issue for issue in validate_ledger(ledger) if issue.severity == "error"]
        self.assertEqual(errors, [], "the converter must emit records the gate accepts")


if __name__ == "__main__":
    unittest.main()
