import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from raed_agritrust.dashboard.pipeline_download import PipelineDownloadManager
from raed_agritrust.dashboard.raw_only import RawIndex, handler_for


class RawOnlyTests(unittest.TestCase):
    def test_raw_index_creates_missing_raw_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse((root / "data" / "raw").exists())
            index = RawIndex(root)
            self.assertTrue((root / "data" / "raw").is_dir())
            self.assertEqual(index.files, [])
            self.assertEqual(index.total_bytes, 0)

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
                self.assertIn("原始数据观测台", body)
                self.assertIn('/defense', body)

                status, body = get("/defense")
                self.assertEqual(status, 200)
                self.assertIn("开题答辩", body)
                self.assertIn("R1", body)
                self.assertNotIn("__FILE_COUNT__", body)
                self.assertNotIn("__RAW_BYTES__", body)
                self.assertNotIn("__OBJECT_COUNT__", body)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
