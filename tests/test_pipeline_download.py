import json
import unittest
from pathlib import Path

from raed_agritrust.dashboard import pipeline_download as pd

ROOT = Path(__file__).resolve().parents[1]


class PipelineDownloadContract(unittest.TestCase):
    def test_catalog_only_uses_committed_zero_spend_plans(self):
        catalog = pd.catalog(ROOT)
        self.assertEqual(catalog["schema_version"], "pipeline-download-sources-v1")
        self.assertEqual(catalog["runner"], "scripts/run_public_acquisition.py")
        self.assertTrue(catalog["resumable"])
        self.assertGreaterEqual(len(catalog["items"]), 3)
        for item in catalog["items"]:
            self.assertTrue((ROOT / item["config"]).is_file())
            self.assertGreater(item["object_count"], 0)
            self.assertTrue(item["object_ids"])
            self.assertTrue(item["hosts"])

    def test_build_plan_is_deterministic_and_bounded(self):
        sources = pd.catalog(ROOT)["items"]
        source = next(item for item in sources if len(item["object_ids"]) > 3)
        path_a, plan_a = pd.build_plan(ROOT, source["id"])
        path_b, plan_b = pd.build_plan(ROOT, source["id"])
        self.assertEqual(path_a, path_b)
        self.assertEqual(plan_a, plan_b)
        self.assertTrue(path_a.is_file())
        self.assertTrue(str(path_a.relative_to(ROOT)).startswith("data/interim/pipeline-download-ui/plans/"))
        self.assertTrue(plan_a["run_id"].startswith("ui-"))
        for obj in plan_a["objects"]:
            self.assertTrue(obj["path"].startswith("data/raw/pipeline-download/"))
            self.assertTrue(obj["dashboard_original_path"])

    def test_single_object_plan_keeps_target_and_stable_run_id(self):
        sources = pd.catalog(ROOT)["items"]
        source = next(item for item in sources if len(item["object_ids"]) > 3)
        object_id = source["object_ids"][0]
        path_a, plan_a = pd.build_plan(ROOT, source["id"], object_id)
        path_b, plan_b = pd.build_plan(ROOT, source["id"], object_id)
        self.assertEqual(path_a, path_b)
        self.assertEqual(len(plan_a["objects"]), 1)
        self.assertEqual(plan_a["objects"][0]["object_id"], object_id)
        self.assertTrue(plan_a["run_id"].startswith("ui-"))
        self.assertLessEqual(len(plan_a["run_id"]), 90)

    def test_progress_reports_raw_paths_without_network(self):
        sources = pd.catalog(ROOT)["items"]
        source = next(item for item in sources if len(item["object_ids"]) > 0)
        _, plan = pd.build_plan(ROOT, source["id"], source["object_ids"][0])
        state = pd.progress(ROOT, plan)
        self.assertEqual(len(state["targets"]), 1)
        self.assertTrue(state["targets"][0]["path"].startswith(str(ROOT / "data" / "raw")))
        self.assertIn(state["targets"][0]["state"], {"pending", "downloading", "verified-or-cached"})

    def test_rejects_unregistered_sources_and_objects(self):
        with self.assertRaises(Exception):
            pd.build_plan(ROOT, "does-not-exist")
        sources = pd.catalog(ROOT)["items"]
        source = sources[0]
        with self.assertRaises(Exception):
            pd.build_plan(ROOT, source["id"], "not-an-object")
        with self.assertRaises(Exception):
            pd.build_plan(ROOT, "../configs/acquisition/hse-authorisation-notices-20261104-01")


    def test_transient_error_then_success_is_not_reported(self):
        lines = [
            json.dumps({"object": "a", "error": "TLS handshake timed out"}),
            json.dumps({"object": "a", "transferred": 100}),
            json.dumps({"schema_version": "public-acquisition-queue-v1", "status": "snapshot_complete"}),
        ]
        self.assertEqual(pd.queue_failure(lines), "")

    def test_last_error_per_object_is_reported(self):
        lines = [
            json.dumps({"object": "a", "error": "transient"}),
            json.dumps({"object": "a", "transferred": 100}),
            json.dumps({"object": "b", "error": "SHA256 mismatch"}),
        ]
        self.assertIn("b: SHA256 mismatch", pd.queue_failure(lines))
        self.assertNotIn("transient", pd.queue_failure(lines))


if __name__ == "__main__":
    unittest.main()
