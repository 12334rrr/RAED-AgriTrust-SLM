from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest
from unittest.mock import patch

from raed_agritrust.dashboard.defense import DEMO, Defense
from raed_agritrust.dashboard.pipeline_download import PipelineDownloadError, PipelineDownloadManager, build_plan
from raed_agritrust.dashboard.raw_only import RawIndex

ROOT = Path(__file__).resolve().parents[1]


class DefensePreflightTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        shutil.copytree(ROOT / "configs/acquisition", self.root / "configs/acquisition")
        self.jobs = PipelineDownloadManager(self.root)
        self.view = Defense(RawIndex(self.root), self.jobs)

    def test_demo_preflight_and_selection_binding(self):
        selection = {"sources": list(DEMO), "quantity": 1}
        quote = self.view.quote(selection)
        self.assertEqual((quote["count"], quote["min_bytes"], quote["max_bytes"]), (3, 5482, 5482))
        with patch.object(self.jobs, "start_plan", side_effect=lambda *_, request_id: {"job_id": request_id}) as start:
            result = self.view.start({**selection, "quote": quote["quote"]})
            self.assertEqual(len(result["jobs"]), 3)
            self.assertEqual([len(call.args[-1]["objects"]) for call in start.call_args_list], [1, 1, 1])
            with self.assertRaisesRegex(PipelineDownloadError, "变化"):
                self.view.start({"sources": [DEMO[0]], "quantity": 1, "quote": quote["quote"]})

    def test_integer_range_archive_unknown_and_disk_bounds(self):
        for quantity in (0, True, 1.5, 2, 201):
            with self.subTest(quantity=quantity), self.assertRaises(PipelineDownloadError):
                self.view.quote({"sources": list(DEMO), "quantity": quantity})
        with self.assertRaisesRegex(PipelineDownloadError, "起始"):
            self.view.quote({"sources": [DEMO[0]], "quantity": 1, "first": 0})
        fast = self.view.quote({"sources": [DEMO[0]], "quantity": 2, "first": 2})
        self.assertEqual(fast["groups"][0]["first"], 2)
        unknown = self.view.quote({"sources": ["figshare-current"], "quantity": 1})
        self.assertEqual((unknown["min_bytes"], unknown["unknown_sizes"]), (0, 1))
        self.assertGreater(unknown["max_bytes"], 0)
        for source, name in (("figshare-current", "figshare-oai-sets.xml"), ("ilri-current", "rights.html")):
            _, plan = build_plan(self.root, source)
            self.assertEqual(plan["objects"][0]["path"], f"data/raw/pipeline-download/{source}/{name}")
        with patch("raed_agritrust.dashboard.defense.shutil.disk_usage") as storage:
            storage.return_value.free = 0
            selection = {"sources": ["benchmark-the-crop"], "quantity": 1}
            quote = self.view.quote(selection)
            self.assertEqual(quote["archives"], 1)
            self.assertGreater(quote["known_members"], 0)
            self.assertFalse(quote["ok"])
            with self.assertRaisesRegex(PipelineDownloadError, "磁盘空间不足"):
                self.view.start({**selection, "quote": quote["quote"]})

    def test_expired_quote_and_unregistered_source_are_rejected(self):
        selection = {"sources": [DEMO[0]], "quantity": 1}
        with patch("raed_agritrust.dashboard.defense.time.time", return_value=0):
            quote = self.view.quote(selection)
        with self.assertRaisesRegex(PipelineDownloadError, "过期"):
            self.view.start({**selection, "quote": quote["quote"]})
        for source in ("https://example.invalid/object", "pmc-inventory-20261023"):
            with self.assertRaisesRegex(PipelineDownloadError, "来源暂不可用"):
                self.view.quote({"sources": [source], "quantity": 1})
