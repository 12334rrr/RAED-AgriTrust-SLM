import hashlib
import json
import tempfile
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


    def _verification_root(self, body: bytes):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        config_dir = root / "configs" / "acquisition"
        config_dir.mkdir(parents=True)
        spec = {
            "object_id": "object-1",
            "source_id": "source-1",
            "dataset": "测试原件",
            "path": "data/raw/external/test/object-1.txt",
            "url": "https://example.invalid/object-1.txt",
            "rights": {"download": "yes"},
            "format": "text",
            "max_bytes": 1024,
            "expected_bytes": len(body),
            "expected_sha256": hashlib.sha256(body).hexdigest(),
        }
        config = {
            "schema_version": pd.SCHEMA,
            "spend_cap": 0,
            "run_id": "test-verification-run",
            "allowed_hosts": ["example.invalid"],
            "expanded_max_bytes": 4096,
            "sources": [{"source_id": "source-1"}],
            "objects": [spec],
        }
        (config_dir / "dashboard-raw-sources.json").write_text(json.dumps({
            "schema": "dashboard-raw-sources-v1",
            "sources": {"test-source-01": {"plan": "test-source-01.json", "family": "test"}},
        }))
        (config_dir / "test-source-01.json").write_text(json.dumps(config), encoding="utf-8")
        _, plan = pd.build_plan(root, "test-source-01")
        target = root / plan["objects"][0]["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        return root, plan, target

    def test_verify_plan_accepts_matching_raw_file(self):
        body = b"hello raw world\n"
        root, plan, _ = self._verification_root(body)
        report = pd.verify_plan(root, plan)
        self.assertTrue(report["ok"])
        self.assertEqual(report["verified"], 1)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["actual_bytes"], len(body))
        self.assertEqual(report["items"][0]["sha256"], hashlib.sha256(body).hexdigest())

    def test_verify_uses_max_bytes_as_ceiling(self):
        root, plan, target = self._verification_root(b"raw object without a fixed length")
        del plan["objects"][0]["expected_bytes"]
        report = pd.verify_plan(root, plan)
        self.assertTrue(report["ok"])
        self.assertIsNone(report["items"][0]["expected_bytes"])
        plan["objects"][0]["max_bytes"] = target.stat().st_size - 1
        self.assertFalse(pd.verify_plan(root, plan)["ok"])

    def test_verify_plan_rejects_corrupted_raw_file(self):
        root, plan, target = self._verification_root(b"hello raw world\n")
        target.write_bytes(b"hello raw worlX\n")
        report = pd.verify_plan(root, plan)
        self.assertFalse(report["ok"])
        self.assertEqual(report["failed"], 1)
        self.assertTrue(any("SHA256" in error for error in report["items"][0]["errors"]))

    def test_entire_source_and_restore_job_use_same_key_on_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = pd.PipelineDownloadManager(Path(tmp))
            for source_id in ("restore-all", "test-source"):
                job = {"source_id": source_id, "status": "running", "plan": {"run_id": source_id + "-test"}}
                manager._jobs[source_id] = job
                self.assertIs(manager._active_job(source_id + "-test"), job)
                self.assertIsNone(manager._active_job(source_id + "-different-plan"))

    def test_terminal_selection_keeps_its_outcome_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan_path, plan = pd._save_plan(root, {"run_id": "ui-fixture-batch", "dashboard_publish_extensions": True})
            manager = pd.PipelineDownloadManager(root)
            target = {"object_id": "slow", "state": "downloading"}
            job = {"id": "old-cancelled", "source_id": "fixture", "object_id": "", "status": "cancelled",
                   "created_at": "2026-12-11T05:33:48+00:00", "finished_at": "2026-12-11T05:33:51+00:00",
                   "returncode": -15, "error": "已取消", "plan_path": str(plan_path.relative_to(root)),
                   "plan": plan, "targets": [target], "transferred_bytes": 3, "expected_bytes": 6,
                   "received_bytes": 3, "percent": 50}
            manager._save(job)
            restarted = pd.PipelineDownloadManager(root).status(job["id"])
            self.assertEqual(restarted["targets"], [target])
            self.assertEqual(restarted["received_bytes"], 3)
            self.assertEqual(restarted["status"], "cancelled")

    def test_public_job_exposes_browser_compatible_job_id(self):
        manager = pd.PipelineDownloadManager(ROOT)
        public = manager._public({"id": "abc123", "status": "completed", "log": []})
        self.assertEqual(public["id"], "abc123")
        self.assertEqual(public["job_id"], "abc123")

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
