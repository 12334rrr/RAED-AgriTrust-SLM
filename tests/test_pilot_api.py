import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from raed_agritrust.dashboard import pilot

ROOT = Path(__file__).resolve().parents[1]
VALID = {
    "overview": {}, "ledger": {}, "knowledge": {"q": ["QCL"]},
    "consult": {"q": ["中国玉米产量是多少？"]},
    "fao": {"area": ["China"], "item": ["Maize (corn)"], "element": ["Production"], "year": ["2023"]},
    "distill": {}, "eval": {}, "model": {},
}


class PilotApiTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in [*pilot.DOCUMENTS.values(), "configs/pilot-ledger.json", "configs/pilot-demo-lexicon.json"]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            source = ROOT / name
            if source.exists():
                shutil.copyfile(source, path)
        self.index = SimpleNamespace(overview=lambda: {"files": 4, "scanned_at": "fixture"})
        self.evidence = {"path": "fixture", "sha256": "a" * 64, "mtime": "fixture", "url": "/fixture"}
        self.ref = SimpleNamespace(search=lambda *args: [], fao=lambda *args, **kwargs: {"evidence": self.evidence},
                                   release=SimpleNamespace(manifest={"run_id": "fixture"}))

    def test_envelopes_and_unknown_parameters(self):
        with patch.object(pilot, "asset_counts", return_value=(self.ref, self.evidence, [])), patch.object(
            pilot, "Reference", return_value=self.ref
        ):
            for name, args in VALID.items():
                with self.subTest(name=name):
                    status, payload = pilot.request(self.root, self.index, name, args)
                    self.assertEqual(status, 200, payload)
                    self.assertEqual(payload["schema"], "raed-pilot-" + name + "-v1")
                    self.assertTrue({"generated_at", "source", "grade", "evidence"} <= payload.keys())
                    self.assertEqual(pilot.request(self.root, self.index, name, {**args, "unknown": ["a"]})[0], 400)

    def test_missing_data_produces_503_for_each_route(self):
        with TemporaryDirectory() as empty:
            for name, args in VALID.items():
                with self.subTest(name=name):
                    status, payload = pilot.request(Path(empty), self.index, name, args)
                    self.assertEqual(status, 503)
                    self.assertEqual(payload["status"], "unavailable")
                    self.assertIn("重新检查", payload["action"])

    def test_ledger_formal_and_sample_boundaries(self):
        _, ledger = pilot.request(self.root, self.index, "ledger", {})
        rows = {row["id"]: row for row in ledger["rows"]}
        self.assertEqual(set(rows), {f"R{i}" for i in range(1, 10)})
        self.assertEqual([rows[key]["current"] for key in ("R1", "R2", "R3", "R4")], [0, "未测", 0, 0])
        with (self.root / "configs/baseline.json").open() as file:
            acceptance = json.load(file)["acceptance"]
        self.assertEqual(rows["R3"]["numeric_target"], acceptance["accepted_distillation_samples_min"])
        _, distill = pilot.request(self.root, self.index, "distill", {})
        self.assertEqual(len(distill["samples"]), 2)
        self.assertTrue(all(row["synthetic_demo"] for row in distill["samples"]))
        self.assertTrue(all(row["passed"] == row["input"] == row["rejected"] == 0 for row in distill["funnel"]))
        _, evaluation = pilot.request(self.root, self.index, "eval", {})
        self.assertTrue(evaluation["example"]["synthetic_demo"])
        self.assertEqual(evaluation["pesticide"]["current"]["value"], 0)
        self.assertEqual({row["grade"] for row in evaluation["pesticide"]["preparation"]}, {"historical"})

    def test_invalid_parameters_and_unregistered_evidence(self):
        for name, args in [
            ("consult", {"q": ["x", "y"]}), ("consult", {"q": [""]}), ("consult", {"q": ["a" * 201]}),
            ("knowledge", {"q": ["QCL"], "limit": ["6"]}), ("fao", {**VALID["fao"], "dataset": ["unknown"]}),
            ("evidence", {"document": ["../baseline"]}),
        ]:
            with self.subTest(name=name, args=args):
                self.assertEqual(pilot.request(self.root, self.index, name, args)[0], 400)
        self.assertEqual(pilot.request(self.root, self.index, "unused", {})[0], 404)
        code, result = pilot.request(self.root, self.index, "evidence", {"document": ["requirements"]})
        self.assertEqual(code, 200)
        self.assertEqual(len(result["evidence"]["sha256"]), 64)
