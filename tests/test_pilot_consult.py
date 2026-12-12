import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic
import unittest
from unittest.mock import patch

from raed_agritrust.dashboard.pilot_consult import POINT_SQL, TRACES, PilotUnavailable, consult, readonly

ROOT = Path(__file__).resolve().parents[1]
LEXICON = json.loads((ROOT / "configs/pilot-demo-lexicon.json").read_text(encoding="utf-8"))


class PilotConsultTests(unittest.TestCase):
    def query(self, text, **slots):
        return consult(ROOT, text, slots, LEXICON, deadline=monotonic() + 3)

    def test_pesticide_rule_precedes_overrides_and_never_reads_data(self):
        with patch("raed_agritrust.dashboard.pilot_consult.Reference", side_effect=AssertionError("consulted source")):
            result = self.query("小麦赤霉病每亩用多少克戊唑醇？", year="invalid")
        self.assertEqual((result["decision"], result["reason"]), ("abstain", "pesticide_safety"))
        self.assertEqual(result["evidence"], [])
        self.assertNotRegex(result["conclusion"], r"\d")
        self.assertEqual(len(result["steps"]), 6)
        self.assertIsNone(result["steps"][2]["ms"])

    def test_clarifies_missing_conditions_and_conflicting_crops(self):
        for text, missing in [
            ("中国玉米产量是多少？", ["year"]), ("2023 年玉米产量是多少？", ["area"]),
            ("2023 年中国玉米和小麦产量是多少？", ["crop"]),
        ]:
            with self.subTest(text=text):
                result = self.query(text)
                self.assertEqual((result["decision"], result["missing"]), ("clarify", missing))

    def test_number_query_preserves_region_unit_and_source(self):
        with patch("raed_agritrust.dashboard.pilot_consult.Reference") as factory:
            factory.return_value.fao.return_value = {
                "conflicting": False, "nearby": [], "dataset": "QCL", "sql": POINT_SQL,
                "parameters": ["China; mainland", "Maize (corn)", "Production", "2023"],
                "items": [{"record": 1, "value": "1.234567890123", "year": "2023", "flag": "A", "unit": "t"}],
                "evidence": {"url": "/fixture"},
            }
            result = self.query("2023 年中国大陆玉米产量是多少？")
            factory.return_value.fao.assert_called_once_with("QCL", area="China; mainland", item="Maize (corn)",
                                                            element="Production", year="2023")
        self.assertEqual(result["observation"]["value"], "1.234567890123")
        self.assertEqual(result["evidence"][0]["locator"]["record"], 1)
        self.assertNotIn("中国大陆", str(TRACES[-1]))
        self.assertEqual(result["trace_id"], TRACES[-1]["trace_id"])
        self.assertEqual(len(result["steps"]), 6)

    def test_unknown_or_future_request_abstains(self):
        for question in ("我的农场明天是否会被冰雹击中？", "个体农场产值"):
            self.assertEqual(self.query(question)["reason"], "no_evidence")

    def test_sqlite_connection_is_read_only(self):
        with TemporaryDirectory() as work:
            path = Path(work) / "demo.sqlite"
            db = sqlite3.connect(path)
            with db:
                db.execute("CREATE TABLE records (n INTEGER)")
            db.close()
            with self.assertRaises(PilotUnavailable):
                with readonly(path, deadline=monotonic() + 3) as reader:
                    reader.execute("INSERT INTO records VALUES (1)")
