"""Tests for the raw-extension digest backfill."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from raed_agritrust.data_pipeline.contract import file_hash
import backfill_raw_extension_hashes as backfill


def _entry(root: Path, rel: str, *, sha: str | None = None, drift: bool = False) -> dict:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("wheat irrigation\n", encoding="utf-8")
    stat = path.stat()
    entry = {
        "path": rel,
        "dataset": "test",
        "adapter": "jsonl",
        "source_id": "test-source",
        "role": "primary",
        "bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "parsed_records": None,
        "registered_at": "2026-10-11T20:41:29+00:00",
    }
    if drift:
        entry["bytes"] = stat.st_size + 1
    if sha:
        entry["sha256"] = sha
    return entry


class BackfillTest(unittest.TestCase):
    def _root(self, entries: list[dict]) -> Path:
        root = Path(tempfile.mkdtemp())
        (root / "data/manifests").mkdir(parents=True)
        (root / "data/manifests/dashboard-raw-extensions.json").write_text(
            json.dumps({"schema_version": "dashboard-raw-extensions-v1", "files": entries,
                        "generated_at": "2026-10-11T20:41:29+00:00"}),
            encoding="utf-8",
        )
        return root

    def test_fills_missing_digest_after_frozen_checks(self):
        root = self._root([])
        entry = _entry(root, "data/raw/external/t/a.jsonl")
        (root / "data/manifests/dashboard-raw-extensions.json").write_text(
            json.dumps({"schema_version": "dashboard-raw-extensions-v1", "files": [entry],
                        "generated_at": "2026-10-11T20:41:29+00:00"}),
            encoding="utf-8",
        )
        report = backfill.backfill(root, apply=True)
        self.assertEqual((report["repaired"], report["drifted"]), (1, 0))
        written = json.loads((root / "data/manifests/dashboard-raw-extensions.json").read_text())
        self.assertEqual(written["files"][0]["sha256"], file_hash(root / entry["path"]))

    def test_leaves_drifted_entry_untouched(self):
        root = self._root([])
        entry = _entry(root, "data/raw/external/t/b.jsonl", drift=True)
        (root / "data/manifests/dashboard-raw-extensions.json").write_text(
            json.dumps({"schema_version": "dashboard-raw-extensions-v1", "files": [entry],
                        "generated_at": "2026-10-11T20:41:29+00:00"}),
            encoding="utf-8",
        )
        report = backfill.backfill(root, apply=True)
        self.assertEqual((report["repaired"], report["drifted"]), (0, 1))
        written = json.loads((root / "data/manifests/dashboard-raw-extensions.json").read_text())
        self.assertNotIn("sha256", written["files"][0])

    def test_report_only_does_not_write(self):
        root = self._root([])
        entry = _entry(root, "data/raw/external/t/c.jsonl")
        manifest = root / "data/manifests/dashboard-raw-extensions.json"
        manifest.write_text(json.dumps({"schema_version": "dashboard-raw-extensions-v1",
                                        "files": [entry], "generated_at": "x"}), encoding="utf-8")
        report = backfill.backfill(root, apply=False)
        self.assertEqual(report["repaired"], 1)
        self.assertNotIn("sha256", json.loads(manifest.read_text())["files"][0])


if __name__ == "__main__":
    unittest.main()
