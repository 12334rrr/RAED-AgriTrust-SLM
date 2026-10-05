"""End-to-end contract test for the retrieval evaluation entry point.

This exercises the whole path a researcher would use: the checked-in synthetic
fixtures, the runnable config, and the CLI. It asserts the harness refuses to
present fixture numbers as an experiment, which is the property that keeps a
smoke test from being mistaken for a result.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "data/fixtures"


class RetrievalCliTests(unittest.TestCase):
    def setUp(self):
        scratch = (REPO / ".cache/test-tmp").resolve()
        if not scratch.is_relative_to(REPO):
            raise ValueError("Test scratch directory must stay inside the repository")
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name) / "report.json"

    def run_cli(self, *extra):
        command = [
            sys.executable, "-m", "raed_agritrust.cli", "retrieval-eval",
            "--root", str(REPO),
            "--corpus", str(FIXTURES / "retrieval-corpus.jsonl"),
            "--queries", str(FIXTURES / "retrieval-queries.jsonl"),
            "--qrels", str(FIXTURES / "retrieval-qrels.jsonl"),
            "--manifest", str(FIXTURES / "manifest.json"),
            "--config", str(REPO / "configs/retrieval-baseline.json"),
            "--out", str(self.out),
            *extra,
        ]
        env = dict(os.environ, PYTHONPATH="src")
        return subprocess.run(
            command, cwd=REPO, capture_output=True, text=True, env=env, check=False,
        )

    def test_fixture_run_is_labelled_a_harness_validation(self):
        result = self.run_cli("--retrievers", "bm25")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("harness_validation", result.stdout)
        report = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(report["result_scope"], "harness_validation")
        self.assertTrue(report["synthetic_corpus"])
        self.assertEqual(report["protocol_version"], "retrieval-eval-v1")
        self.assertEqual(report["tokenizer_id"], "cjk-bigram-v1")
        self.assertEqual(report["dataset"]["answerable_queries"], 16)
        self.assertEqual(report["dataset"]["unanswerable_queries"], 4)

    def test_fixture_run_cannot_be_promoted_to_an_experiment(self):
        result = self.run_cli("--retrievers", "bm25", "--scope", "experiment")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.out.exists())

    def test_all_declared_retrievers_produce_a_metric_block(self):
        result = self.run_cli("--retrievers", "bm25,bm25-bigram,hybrid")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(
            [entry["retriever_id"] for entry in report["retrievers"]],
            ["bm25", "bm25-bigram-only", "hybrid-bm25-rrf"],
        )
        for entry in report["retrievers"]:
            self.assertIn("hit@5", entry["metrics"])
            self.assertIn("ndcg@5", entry["metrics"])

    def test_report_carries_no_timestamp_unless_one_is_supplied(self):
        self.run_cli("--retrievers", "bm25")
        report = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertNotIn("generated_at", report)

    def test_supplied_timestamp_is_recorded_verbatim(self):
        self.run_cli("--retrievers", "bm25", "--generated-at", "2026-10-05T00:00:00+08:00")
        report = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(report["generated_at"], "2026-10-05T00:00:00+08:00")


if __name__ == "__main__":
    unittest.main()
