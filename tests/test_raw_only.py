import hashlib
import http.client
import json
import os
import struct
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from io import BytesIO
from zipfile import ZipFile

from raed_agritrust.dashboard.pipeline_download import FROZEN_SOURCE_ID, PipelineDownloadManager, build_plan
from raed_agritrust.dashboard.raw_only import RawIndex, handler_for


class RawOnlyTests(unittest.TestCase):
    def test_frozen_plan_accepts_only_registered_source_families(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline = {'physical_manifest_sha256': 'a' * 64, 'cli_frozen_inventory': {'configured_files': 108697},
                        'families': {'pmc': {'baseline_files': 10}}}
            with patch('raed_agritrust.dashboard.pipeline_download.coverage', return_value=baseline):
                _, descriptor = build_plan(root, FROZEN_SOURCE_ID, 'pmc')
                self.assertEqual(descriptor, {'frozen_recovery': True, 'family': 'pmc', 'baseline_sha256': 'a' * 64})
                with self.assertRaises(ValueError):
                    build_plan(root, FROZEN_SOURCE_ID, '../../outside')

    def test_raw_index_creates_missing_raw_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse((root / "data" / "raw").exists())
            index = RawIndex(root)
            self.assertTrue((root / "data" / "raw").is_dir())
            self.assertEqual(index.files, [])
            self.assertEqual(index.total_bytes, 0)

    def test_historical_pmc_can_be_read_using_the_frozen_lock_without_a_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = "data/raw/external/pmc/test-release"
            sources = {
                "metadata/PMC123.1.json": json.dumps({"pmcid": "PMC123", "version": 1, "license_code": "CC BY",
                    "is_retracted": False, "is_pmc_openaccess": True, "title": "Cassava statistics"}).encode(),
                "metadata/PMC456.1.json": json.dumps({"pmcid": "PMC456", "version": 1, "license_code": "CC BY",
                    "is_retracted": True, "is_pmc_openaccess": True, "title": "Withdrawn"}).encode(),
                "xml/PMC123.1.xml": (b'<article><front><article-meta><title-group><article-title>Cassava statistics'
                    b'</article-title></title-group></article-meta></front><body><p>Harvest observations.</p></body></article>'),
            }
            rows = []
            for name, body in sources.items():
                rel = f"{prefix}/{name}"
                file = root / rel
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(body)
                fulltext = name.endswith(".xml")
                key = f"{file.stem}/{file.name}" if fulltext else name
                rows.append("\t".join((rel, str(len(body)), hashlib.sha256(body).hexdigest(), key,
                    hashlib.md5(body).hexdigest(), "CC BY" if fulltext else "-")))
            config = root / "configs/acquisition"
            folder = config / "pmc-frozen-20261211"
            folder.mkdir(parents=True)
            lock = ("\n".join(rows) + "\n").encode()
            (folder / "objects.tsv").write_bytes(lock)
            (config / "dashboard-raw-coverage.json").write_text(json.dumps({"physical_manifest_sha256": "base"}))
            (folder / "receipt.json").write_text(json.dumps({"baseline_sha256": "base", "inventory_release": "test",
                "objects": len(sources), "bytes": sum(map(len, sources.values())), "lock_sha256": hashlib.sha256(lock).hexdigest()}))
            index = RawIndex(root)
            metadata = f"{prefix}/metadata/PMC123.1.json".removeprefix("data/raw/")
            item = index.detail(metadata)
            self.assertTrue(item["preview_pending"])
            self.assertEqual(item["uses"], {"index": "unknown", "train": "unknown"})
            self.assertEqual(index.page("", "cassava statistics", 0, 2, preview_only=True)["items"][0]["path"], metadata)
            self.assertEqual(index.preview(metadata)["fields"]["title"], "Cassava statistics")
            self.assertFalse(index.detail(metadata.replace("PMC123", "PMC456"))["previewable"])
            xml = index.preview(f"{prefix}/xml/PMC123.1.xml".removeprefix("data/raw/"))
            self.assertEqual(xml["paragraphs"], ["Harvest observations."])
            file = root / "data/raw" / metadata
            stamp = file.stat()
            file.write_bytes(file.read_bytes().replace(b"Cassava", b"Sorghum"))
            os.utime(file, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            with self.assertRaisesRegex(ValueError, "原件内容已变化"):
                index.preview(metadata)

    def test_catalogue_separates_frozen_preview_and_restricted_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "data/raw/external/pmc/example/PMC123.1.json"
            path = root / rel
            path.parent.mkdir(parents=True)
            body = json.dumps({"pmcid": "PMC123", "version": 1, "license_code": "CC BY",
                               "is_retracted": False, "is_pmc_openaccess": True,
                               "title": "Outside the allowed fields"}).encode()
            path.write_bytes(body)
            info = path.stat()
            metadata = {"path": rel, "bytes": len(body), "mtime_ns": info.st_mtime_ns,
                        "sha256": hashlib.sha256(body).hexdigest(), "source_id": "pmc-oa-s3-metadata"}
            manifest = root / "data/manifests"
            manifest.mkdir()
            (manifest / "dashboard-raw-extensions.json").write_text(json.dumps({"files": [metadata]}))
            (manifest / "dashboard-raw-display.json").write_text(json.dumps({
                "schema": "dashboard-raw-display-v1",
                "entries": {rel: {**metadata, "kind": "pmc-fields"}},
            }))
            bench = root / "data/raw/AgMMU-local/example.png"
            bench.parent.mkdir()
            bench.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 640, 480))
            (path.parent / "example.xml.rebuild-download-partial").write_bytes(b"unfinished")
            index = RawIndex(root)
            self.assertEqual(len(index.files), 2)
            self.assertEqual(index.groups["pmc"]["previewable"], 1)
            self.assertEqual(index.page("", "", 0, 10, family="agmmu", kind="image")["total"], 1)
            bench_rel = str(bench.resolve().relative_to(index.raw))
            image = index.detail(bench_rel)
            self.assertEqual(image["scope"], "评测侧")
            self.assertEqual((image["width"], image["height"]), (640, 480))
            self.assertFalse(image["previewable"])
            self.assertEqual(index.overview()["status_counts"], {"verified": 1, "historical": 0, "unverified": 1})
            with self.assertRaises(ValueError):
                index.preview(bench_rel)
            text_rel = str(path.resolve().relative_to(index.raw))
            preview = index.preview(text_rel)
            self.assertEqual(preview["fields"]["pmcid"], "PMC123")
            self.assertNotIn("title", preview["fields"])
            path.write_bytes(body.replace(b"PMC123", b"PMC456"))
            os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
            with self.assertRaisesRegex(ValueError, "原件内容已变化"):
                index.preview(text_rel)

    def test_reviewed_csv_requires_the_exact_frozen_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "data/raw/govuk/form.csv"
            path = root / rel
            path.parent.mkdir(parents=True)
            body = 'Name,Unit\r\n"Cost, estimated",£\r\n'.encode('cp1252')
            path.write_bytes(body)
            stamp = path.stat()
            entry = {"path": rel, "bytes": len(body), "mtime_ns": stamp.st_mtime_ns,
                     "sha256": hashlib.sha256(body).hexdigest(), "source_id": "public-form"}
            manifest = root / "data/manifests/dashboard-raw-extensions.json"
            manifest.parent.mkdir()
            manifest.write_text(json.dumps({"files": [entry]}))
            pin = {**entry, "mode": "table", "licence": "OGL", "credit": "Publisher", "upstream": "https://example.org/form.csv"}
            source = {"id": "form", "family": "govuk", "run_id": "abc", "demo": "form",
                      "objects": [{"id": "form", "path": rel}], "reviewed_previews": {rel: pin}}
            with patch("raed_agritrust.dashboard.raw_only.catalog", return_value={"items": [source]}):
                index = RawIndex(root)
                file = "govuk/form.csv"
                self.assertEqual(index.overview()["samples"], {"form": file})
                self.assertEqual(index.overview()["groups"]["govuk"]["type_bytes"], {"table": len(body)})
                self.assertEqual(index.detail(file)["licence"], "OGL")
                preview = index.preview(file)
                self.assertEqual(preview["columns"], ["Name", "Unit"])
                self.assertEqual(preview["rows"], [["Cost, estimated", "£"]])

                pin["sha256"] = "0" * 64
                index.refresh()
                self.assertEqual(index.overview()["samples"], {})
                with self.assertRaises(ValueError):
                    index.preview(file)

    def test_pdf_preview_requires_exact_approved_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "data/raw/pmc/article.pdf"
            path = root / rel
            path.parent.mkdir(parents=True)
            body = b"%PDF-1.7\nexample"
            path.write_bytes(body)
            stamp = path.stat()
            entry = {"path": rel, "bytes": len(body), "mtime_ns": stamp.st_mtime_ns,
                     "sha256": hashlib.sha256(body).hexdigest(), "source_id": "pmc-reading"}
            manifest = root / "data/manifests/dashboard-raw-extensions.json"
            manifest.parent.mkdir()
            manifest.write_text(json.dumps({"files": [entry]}))
            pin = {**entry, "mode": "pdf", "licence": "CC BY-NC-ND", "credit": "PMC", "upstream": "https://example.org/article.pdf"}
            source = {"id": "article", "family": "pmc", "run_id": "abc", "demo": None,
                      "objects": [{"id": "pdf", "path": rel}], "reviewed_previews": {rel: pin}}
            with patch("raed_agritrust.dashboard.raw_only.catalog", return_value={"items": [source]}):
                index = RawIndex(root)
                self.assertEqual(index.pdf("pmc/article.pdf"), body)
                self.assertEqual(index.preview("pmc/article.pdf")["mode"], "pdf")
                path.write_bytes(body.replace(b"example", b"changed"))
                os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                with self.assertRaisesRegex(ValueError, "原件内容已变化"):
                    index.pdf("pmc/article.pdf")

    def test_jpeg_media_uses_registered_permissions_and_correct_mime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "data/raw/govuk"
            raw.mkdir(parents=True)
            # Minimal JPEG frame header for the MIME and dimension checks.
            body = bytes.fromhex("ffd8ffc0000b080002000301011100ffd9")
            approved = raw / "approved.jpg"
            approved.write_bytes(body)
            (raw / "restricted.jpg").write_bytes(body)
            rel = "data/raw/govuk/approved.jpg"
            pin = {"path": rel, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                   "mode": "jpeg", "licence": "Fixture permission"}
            source = {"id": "jpg", "family": "govuk", "run_id": "test", "demo": None,
                      "objects": [{"id": "jpg", "path": rel}], "reviewed_previews": {rel: pin}}
            with patch("raed_agritrust.dashboard.raw_only.catalog", return_value={"items": [source]}):
                index = RawIndex(root)
                items = index.media(0, 10)["items"]
                self.assertEqual([item["preview_mode"] for item in items], ["jpeg", "metadata"])
                self.assertEqual((items[0]["width"], items[0]["height"]), (3, 2))
                self.assertEqual(index.image("govuk/approved.jpg"), (body, "image/jpeg"))
                with self.assertRaisesRegex(ValueError, "没有已登记"):
                    index.image("govuk/restricted.jpg")

    def test_zip_members_are_listed_and_sampled_without_unpacking(self):
        data = BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("records.csv", "name,value\ncassava,1\n")
            archive.writestr("documentation.bin", b"sample")
        result = RawIndex._zip_preview("data.zip", data, "records.csv")
        self.assertEqual(result["text"], "name,value\ncassava,1\n")
        self.assertEqual(result["columns"], ["name", "value"])
        self.assertEqual(result["rows"], [["cassava", "1"]])
        self.assertEqual([(entry["name"], entry["previewable"]) for entry in result["members"]],
                         [("records.csv", True), ("documentation.bin", False)])
        with self.assertRaises(ValueError):
            RawIndex._zip_preview("data.zip", data, "../records.csv")

    def test_raw_and_defense_pages_are_served(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = RawIndex(root)
            jobs = PipelineDownloadManager(root)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(index, jobs))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_port

                def get(path: str):
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}"})
                    response = conn.getresponse()
                    body = response.read().decode("utf-8")
                    conn.close()
                    return response.status, body

                status, body = get("/")
                self.assertEqual(status, 200)
                self.assertIn('id="navigation"', body)
                self.assertIn('id="rawDialog"', body)
                self.assertNotIn('class="research-shortcuts"', body)
                self.assertNotIn('id="downloadFrame"', body)
                self.assertIn('id="downloadNotice"', body)
                status, body = get('/raw')
                self.assertEqual(status, 200)
                self.assertIn("原始数据观测台", body)
                self.assertIn('/defense', body)
                self.assertIn('/assets/raw-console.css', body)
                status, body = get('/raw?embedded=1')
                self.assertEqual(status, 200)
                self.assertIn('class="raw-embedded"', body)
                self.assertEqual(get("/research")[0], 200)
                self.assertEqual(get("/library")[0], 200)
                status, body = get('/library?workspace=1')
                self.assertEqual(status, 200)
                self.assertIn('class="in-workspace"', body)
                self.assertIn('href="/#workbench/text-training" target="_top"', body)
                self.assertNotIn('class="in-workspace"', get('/library')[1])
                status, body = get("/download")
                self.assertEqual(status, 200)
                self.assertIn('id="downloadNotice"', body)
                self.assertNotIn('id="downloadFrame"', body)
                status, body = get("/missing-page")
                self.assertEqual(status, 404)
                self.assertIn("找不到页面", body)
                status, body = get("/api/summary")
                self.assertEqual(status, 503)
                self.assertIn("加工快照", body)
                status, body = get("/api/capabilities")
                self.assertEqual(status, 200)
                capabilities = json.loads(body)
                self.assertEqual(capabilities["snapshot"]["status"], "not_mounted")
                self.assertEqual(capabilities["raw"]["files"], 0)
                status, body = get("/api/download-catalog")
                self.assertEqual(status, 200)
                self.assertIn("library", body)
                self.assertEqual(get("/api/raw-page")[0], 410)
                self.assertEqual(get('/api/raw/pdf?path=pmc/unknown.pdf')[0], 400)
                self.assertEqual(get('/assets/raw-console.css')[0], 200)
                self.assertEqual(get('/api/pipeline-download/jobs?target_limit=201')[0], 400)

                status, body = get("/defense")
                self.assertEqual(status, 200)
                self.assertIn('id="pilotContent"', body)
                self.assertIn('id="navigation"', body)
                self.assertNotIn("__FILE_COUNT__", body)
                self.assertNotIn("__RAW_BYTES__", body)
                self.assertNotIn("__OBJECT_COUNT__", body)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
