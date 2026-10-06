"""Guards that keep required evidence files inside version control.

An over-broad .gitignore silently drops a compliance artifact from the
repository without failing anything. That happened once: an unanchored
"models/" rule matched configs/models/ and excluded the model lock file.
These checks turn that class of mistake into a test failure.
"""

import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Files that must be tracked: losing any of them loses evidence.
REQUIRED_TRACKED = (
    "configs/models/bge-m3.lock.json",
    "configs/retrieval-baseline.json",
    "configs/baseline.json",
    "configs/eval-set.json",
    "docs/protocols/retrieval-evaluation-protocol.md",
    "docs/protocols/r4-evalset-protocol.md",
    "docs/adr/0004-r4-evalset-pipeline.md",
    "docs/compliance/dependencies.csv",
    "docs/compliance/model-fetch.md",
    "data/fixtures/manifest.json",
    "data/fixtures/retrieval-corpus.jsonl",
    "data/fixtures/retrieval-queries.jsonl",
    "data/fixtures/retrieval-qrels.jsonl",
)


class IgnoreRuleTests(unittest.TestCase):
    def test_required_evidence_files_are_not_gitignored(self):
        for relative in REQUIRED_TRACKED:
            with self.subTest(path=relative):
                self.assertTrue((REPO / relative).exists(), f"{relative} is missing")
                result = subprocess.run(
                    ["git", "check-ignore", "--quiet", relative],
                    cwd=REPO, capture_output=True, text=True, check=False,
                )
                # exit 0 means the path IS ignored; exit 1 means it is not.
                self.assertEqual(
                    result.returncode, 1,
                    f"{relative} is excluded by .gitignore: {result.stdout.strip()}",
                )

    def test_model_weights_directories_stay_ignored(self):
        for relative in ("models/bge-m3/pytorch_model.bin", "artifacts/report.json",
                         "outputs/run.json", "logs/serve.log", "data/raw/secret.pdf"):
            with self.subTest(path=relative):
                result = subprocess.run(
                    ["git", "check-ignore", "--quiet", relative],
                    cwd=REPO, capture_output=True, text=True, check=False,
                )
                self.assertEqual(
                    result.returncode, 0,
                    f"{relative} should stay ignored but is not",
                )


if __name__ == "__main__":
    unittest.main()
