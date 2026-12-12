"""Synthetic engineering fixtures only; these are not agricultural evidence."""
from contextlib import closing
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zlib

from raed_agritrust.dashboard.data import DashboardError, Snapshot, unpack, load_json, MAX_JSON_BYTES
from raed_agritrust.dashboard.qualification import QualificationView
from raed_agritrust.dashboard.raw import RawReader, json_array
from raed_agritrust.dashboard.server import handler_for


class DashboardTests(unittest.TestCase):
    def test_large_raw_registry_has_separate_bound_and_keeps_file_freeze(self):
        registry=self.root/'data/manifests/dashboard-raw-extensions.json'
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({'schema_version':'dashboard-raw-extensions-v1','files':[self.primary],
                                        'synthetic_padding':'x'*(MAX_JSON_BYTES+1)}))
        with self.assertRaises(DashboardError):load_json(registry)
        self.snapshot.refresh_raw_extensions()
        self.assertEqual(len(self.snapshot.raw_extensions['accepted']),1)
        self.raw_file.write_text('[]')
        self.snapshot.refresh_raw_extensions()
        self.assertEqual(self.snapshot.raw_extensions['accepted'],[])
        self.assertEqual(self.snapshot.raw_extensions['skipped'][0]['reason'],'frozen_check_failed')
        with patch('raed_agritrust.dashboard.data.MAX_RAW_REGISTRY_BYTES',1024),self.assertRaises(DashboardError):
            self.snapshot.refresh_raw_extensions()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="dashboard-fixture-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        run = "synthetic-test"
        self.raw_file = self.root / "data/raw/示例.json"
        self.raw_file.parent.mkdir(parents=True)
        self.raw_file.write_text(json.dumps([{"id": i, "question": f"synthetic {i}", "nested": {"html": "<script>data only</script>"}} for i in range(7)], ensure_ascii=False), encoding="utf-8")
        self.primary = {"path": self.raw_file.relative_to(self.root).as_posix(), "role": "primary", "dataset": "FixtureA", "adapter": "json_array", "bytes": self.raw_file.stat().st_size, "mtime_ns": self.raw_file.stat().st_mtime_ns, "parsed_records": 7}
        self.input = {"files": [self.primary], "asset_roles": {"primary": 1}}
        interim = self.root / "data/interim/full-unification" / run
        quarantine = self.root / "data/quarantine/full-unification" / run
        processed = self.root / "data/processed/full-unification" / run
        research = self.root / "docs/research/full-unification" / run
        for path in (interim, quarantine, processed, research):
            path.mkdir(parents=True)
        (interim / "input_manifest.json").write_text(json.dumps(self.input), encoding="utf-8")
        (processed / "COMPLETED").write_text("synthetic fixture", encoding="utf-8")
        (processed / "run_manifest.json").write_text("{}", encoding="utf-8")
        (processed / "empty.jsonl").write_bytes(b"")
        (processed / "dataset_manifest.json").write_text(json.dumps({"files": {"empty": {"path": (processed / "empty.jsonl").relative_to(self.root).as_posix(), "bytes": 0, "rows": 0, "role": "formal"}}}), encoding="utf-8")
        summary = {"counts": {"canonical_unique_records": 3}, "per_source": {"FixtureA": {"content_candidate": 1}, "FixtureB": {}}, "synthetic": True}
        (research / "reviewed-summary.json").write_text(json.dumps(summary), encoding="utf-8")
        self.db = quarantine / "state.sqlite"
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("CREATE TABLE records(rid TEXT PRIMARY KEY,source TEXT,state TEXT,risk INT,benchmark INT,payload BLOB)")
            for i, quality in enumerate(("content_candidate", "needs_review", "metadata_only")):
                record = {"record_id": f"{i + 1:064x}", "content": {"question": f"synthetic {i}"}, "metadata": {"language": "zh"}, "upstream_locator": {"path": self.primary["path"], "position": i}, "synthetic": True}
                conn.execute("INSERT INTO records VALUES(?,?,?,?,?,?)", (record["record_id"], "FixtureA" if i < 2 else "FixtureB", quality, i % 2, int(i == 2), zlib.compress(json.dumps(record).encode())))
            conn.commit()
        self.hash_before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.snapshot = Snapshot(self.root, run)
        self.snapshot.start_index()
        deadline = time.monotonic() + 5
        while self.snapshot.index_status()["status"] == "building" and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(self.snapshot.index_status()["status"], "ready")

    def test_unified_routes_share_a_completed_research_snapshot(self):
        from raed_agritrust.dashboard.pipeline_download import PipelineDownloadManager
        from raed_agritrust.dashboard.raw_only import RawIndex, handler_for as unified_handler
        index = RawIndex(self.root)
        handler = unified_handler(index, PipelineDownloadManager(self.root), self.snapshot)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base + "/") as response:
                self.assertIn('id="navigation"', response.read().decode())
            with urlopen(base + "/research") as response:
                self.assertIn("农业数据，全景可见。", response.read().decode())
            with urlopen(base + "/api/info") as response:
                self.assertEqual(json.load(response)["research_run_id"], self.snapshot.run_id)
            with urlopen(base + "/api/capabilities") as response:
                self.assertEqual(json.load(response)["snapshot"], {
                    "status": "ready", "run_id": self.snapshot.run_id,
                })
            with urlopen(base + "/api/records?limit=1") as response:
                self.assertEqual(json.load(response)["total"], 3)
            with urlopen(base + "/acquisition") as response:
                self.assertEqual(response.url, base + "/#acquisition")
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(base + "/api/records", headers={"Origin": "https://example.invalid"}))
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_keyset_pages_and_json_keep_original_database_unchanged(self):
        first = self.snapshot.records_page(limit=1, include_json=True)
        second = self.snapshot.records_page(limit=1, after=first["next_cursor"], include_json=True)
        self.assertEqual(first["total"], 3)
        self.assertNotEqual(first["items"][0]["rid"], second["items"][0]["rid"])
        self.assertTrue(first["items"][0]["record"]["synthetic"])
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), self.hash_before)

    def test_filter_counts_are_joint_not_independent_estimates(self):
        result = self.snapshot.records_page(source="FixtureA", state="needs_review", risk="1", benchmark="0")
        self.assertEqual(result["total"], 1)
        self.assertEqual(len(result["items"]), 1)

    def test_origin_and_native_json_pages(self):
        record = self.snapshot.record_detail(f"{1:064x}")
        key = record["origin"]["file"]["key"]
        first = self.snapshot.raw.page(key, limit=3)
        second = self.snapshot.raw.page(key, first["next_offset"], limit=3)
        self.assertEqual([item["json"]["id"] for item in first["items"]], [0, 1, 2])
        self.assertEqual([item["json"]["id"] for item in second["items"]], [3, 4, 5])
        self.assertEqual(first["items"][0]["json"]["nested"]["html"], "<script>data only</script>")

    def test_raw_file_change_is_detected(self):
        self.raw_file.write_text("[]", encoding="utf-8")
        with self.assertRaises(DashboardError):
            self.snapshot.raw.page(next(iter(self.snapshot.raw.files)))

    def test_extension_overlap_preserves_frozen_source_and_counts_once(self):
        extra = self.raw_file.with_name("extension.json")
        extra.write_text('[{"id":"extra"}]', encoding="utf-8")
        new_entry = {**self.primary, "path": extra.relative_to(self.root).as_posix(),
                     "dataset": "FixtureExtension", "bytes": extra.stat().st_size,
                     "mtime_ns": extra.stat().st_mtime_ns, "parsed_records": 1}
        path = self.root / "data/manifests/dashboard-raw-extensions.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"files": [
            {**self.primary, "dataset": "Download registration"}, new_entry]}), encoding="utf-8")
        snapshot = Snapshot(self.root, "synthetic-test")
        self.assertEqual(snapshot.input_statistics()["physical_files"], 2)
        self.assertEqual(snapshot.raw.list_files()["total"], 2)
        self.assertEqual(snapshot.raw.list_files(source="FixtureA")["total"], 1)
        self.assertEqual(snapshot.raw.list_files(source="FixtureExtension")["total"], 1)
        self.assertEqual(snapshot.raw.list_files(source="Download registration")["total"], 0)
        original = snapshot.raw.list_files(source="FixtureA")["items"][0]
        self.assertEqual(original["dataset"], "FixtureA")
        self.assertEqual(original["registration_dataset"], "Download registration")

    def test_limits_and_traversal_are_rejected(self):
        for args in ({"limit": 51}, {"limit": 21, "include_json": True}, {"after": -1}, {"prefix": "DROP TABLE"}, {"source": "' OR 1=1"}):
            with self.assertRaises(DashboardError):
                self.snapshot.records_page(**args)
        with self.assertRaises(DashboardError):
            self.snapshot.raw.page("../../CLAUDE.md")
        with self.assertRaises(DashboardError):
            Snapshot(self.root, "../../bad")

    def test_empty_formal_preview_is_empty(self):
        result = self.snapshot.output_preview("empty")
        self.assertEqual(result["items"], [])
        self.assertIsNone(result["next_cursor"])

    def test_index_reuse_and_compressed_size_guard(self):
        reused = Snapshot(self.root, "synthetic-test")
        reused.start_index()
        self.assertTrue(reused.index_status()["reused"])
        self.assertEqual(reused.records_page()["total"], 3)
        with self.assertRaises(DashboardError):
            unpack(zlib.compress(b"x" * (3 * 1024 * 1024)))

    def test_native_json_rejects_trailing_comma_and_truncation(self):
        for value in ('[1,]', '[{"id":1}', '{"not":"array"}'):
            self.raw_file.write_text(value, encoding="utf-8")
            with self.assertRaises(DashboardError):
                list(json_array(self.raw_file))

    def test_http_origin_host_and_path_guards(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(self.snapshot))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base + "/api/info") as response:
                self.assertEqual(json.load(response)["app"], "raed-data-dashboard")
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            with urlopen(base + '/acquisition') as response:
                self.assertTrue(response.geturl().endswith('/#acquisition'))
                self.assertIn('id="knowledgeHome"',response.read().decode())
            for path, headers, expected in (("/api/summary", {"Origin": "https://untrusted.example"}, 403), ("/api/summary", {"Host": "evil.example"}, 403), ("/../../CLAUDE.md", {}, 404)):
                with self.assertRaises(HTTPError) as raised:
                    urlopen(Request(base + path, headers=headers))
                self.assertEqual(raised.exception.code, expected)
        finally:
            server.shutdown(); server.server_close(); worker.join(timeout=2)


class QualificationViewTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="qual-view-fixture-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        run = "qual-synthetic"
        processed = self.root / "data/processed/qualification" / run
        processed.mkdir(parents=True)
        manifest = {"run_id": run, "review_cutoff_date": "2026-10-09", "review_version": "rv1",
                    "formal_counts": {"formal_index_chunks": 0}, "synthetic": True}
        (processed / "qualification_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        interim = self.root / "data/interim/qualification" / run
        interim.mkdir(parents=True)
        rights = {"review_cutoff_date": "2026-10-09", "review_version": "rv1",
                  "researcher_identity": "automated-ai-research:test",
                  "human_approval_required": True, "research_stats": {"researched": 1},
                  "verdict_totals": {"download": {"yes": 0, "no": 0, "unknown": 1}},
                  "dataset_mapping_after": {}, "human_confirmation_procedure": ["..."],
                  "matrix": {"s1": {"status": "rights_review", "rights": {"download": "unknown"},
                                    "human_approval_required": True, "confidence": "low",
                                    "reachability": "unreachable"}}}
        (interim / "rights_report.json").write_text(json.dumps(rights), encoding="utf-8")
        reports = self.root / "docs/research/qualification" / run
        reports.mkdir(parents=True)
        (reports / "readiness-report.json").write_text(json.dumps({"R1": {"qualified": 0}}), encoding="utf-8")
        self.view = QualificationView(self.root)

    def test_runs_and_overview_read_only_small_json(self):
        runs = self.view.runs()
        self.assertEqual(len(runs["runs"]), 1)
        overview = self.view.overview("qual-synthetic")
        self.assertEqual(overview["rights"]["research_stats"]["researched"], 1)
        self.assertEqual(overview["manifest"]["formal_counts"]["formal_index_chunks"], 0)

    def test_unknown_run_and_bad_id_rejected(self):
        with self.assertRaises(DashboardError):
            self.view.overview("missing-run")
        with self.assertRaises(DashboardError):
            self.view.overview("../escape")



class ReleaseViewTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="release-view-fixture-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        run = "auto-release-test"
        processed = self.root / "data/processed/auto-release" / run
        processed.mkdir(parents=True)
        manifest = {"release_version": "auto-agri-release-v2",
                    "qualification_version": "auto-agri-qualification-v2",
                    "overall_status": "ready",
                    "role_status": {"retrieval_corpus": "ready", "ordinary_training": "ready",
                                    "teacher_distillation": "skipped"},
                    "baseline": {"baseline_run": "full-20261008-v3"},
                    "v2_ledger": "data/manifests/auto-release-test/sources.auto-verified.json",
                    "rights_v2": {"status_counts": {"approved": 1},
                                  "verdict_totals": {"download": {"yes": 1, "no": 0, "unknown": 0}},
                                  "stats": {"audited": 1}},
                    "files": {"retrieval/retrieval-corpus.jsonl":
                              {"rows": 7, "bytes": 1234, "sha256": "ab" * 32}},
                    "limitations": ["自动审核不是专家审核"]}
        (processed / "release_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        (processed / "READY.json").write_text(json.dumps(
            {"status": "ready", "counts": {"retrieval_corpus": 7},
             "human_review_performed": False}), encoding="utf-8")
        reports = self.root / "docs/research/auto-release" / run
        reports.mkdir(parents=True)
        (reports / "readiness-report.json").write_text(
            json.dumps({"R1": {"status": "reported_not_accepted"}}), encoding="utf-8")
        from raed_agritrust.dashboard.release import ReleaseView
        self.view = ReleaseView(self.root)

    def test_runs_and_overview(self):
        runs = self.view.runs()
        self.assertEqual(len(runs["runs"]), 1)
        overview = self.view.overview("auto-release-test")
        self.assertEqual(overview["manifest"]["overall_status"], "ready")
        self.assertFalse(overview["rights"]["human_review_performed"])
        self.assertEqual(overview["ready"]["counts"]["retrieval_corpus"], 7)
        self.assertEqual(overview["files"]["retrieval/retrieval-corpus.jsonl"]["rows"], 7)
        self.assertEqual(overview["readiness"]["R1"]["status"], "reported_not_accepted")
        self.assertIn("human_review_performed=false", overview["notice"])

    def test_requirements_use_current_readiness_and_no_historical_pilot(self):
        result = self.view.requirements("auto-release-test")
        panels = {p["id"]: p for p in result["panels"]}
        self.assertEqual(panels["R1"]["status"], "reported_not_accepted")
        self.assertIn("试点0条", panels["R3"]["status"])
        self.assertEqual(panels["R9"]["status"], "本运行教师请求为0")
        self.assertIsNone(result["corpus_funnel"]["input_chunks"])

    def test_release_preview_counts_rows_separately_from_byte_cursor(self):
        base = self.root / "data/processed/auto-release/auto-release-test"
        path = base / "retrieval/retrieval-corpus.jsonl"
        path.parent.mkdir()
        lines = [json.dumps({"chunk_id": f"c{i}", "text": "合成工程夹具"}, ensure_ascii=False) + "\n" for i in range(3)]
        path.write_text("".join(lines), encoding="utf-8")
        manifest_path = base / "release_manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["files"]["retrieval/retrieval-corpus.jsonl"].update(rows=3, bytes=path.stat().st_size)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        page = self.view.preview("auto-release-test", "retrieval/retrieval-corpus.jsonl", limit=1)
        self.assertEqual(page["scanned_rows"], 1)
        self.assertEqual(page["scanned_bytes"], len(lines[0].encode("utf-8")))
        following = self.view.preview("auto-release-test", "retrieval/retrieval-corpus.jsonl", cursor=page["next_cursor"], limit=1)
        self.assertEqual(following["rows"][0]["chunk_id"], "c1")

    def test_unknown_run_and_bad_id_rejected(self):
        with self.assertRaises(DashboardError):
            self.view.overview("missing-run")
        with self.assertRaises(DashboardError):
            self.view.overview("../escape")


if __name__ == "__main__":
    unittest.main()
