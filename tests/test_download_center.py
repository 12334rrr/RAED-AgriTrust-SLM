import unittest

from raed_agritrust.dashboard import download_center as dc


Datasets = {s["id"] for s in dc._CATALOG}


class DownloadCenterContract(unittest.TestCase):
    def test_catalog_shape(self):
        c = dc.catalog(".")
        self.assertEqual(c["schema_version"], "download-center-v1")
        self.assertEqual({i["id"] for i in c["items"]}, Datasets)
        for item in c["items"]:
            for key in ("name", "unit", "description", "purpose", "available", "bytes", "records", "filename"):
                self.assertIn(key, item)
            if item["available"]:
                self.assertGreater(item["bytes"], 0)
                self.assertGreater(item["records"], 0)
                self.assertTrue(item["filename"])

    def test_sample_page_limit(self):
        for name in Datasets:
            with self.subTest(dataset=name):
                s = dc.sample(".", name, 0, 10)
                self.assertEqual(len(s["items"]), 10)
                self.assertGreaterEqual(s["total"], 10)
        with self.assertRaises(Exception):
            dc.sample(".", "text_training", 0, 11)
        with self.assertRaises(Exception):
            dc.sample(".", "unknown_dataset", 0, 10)

    def test_r1_sample_total_matches_qualified(self):
        c = dc.catalog(".")
        r1 = next(i for i in c["items"] if i["id"] == "r1_qualification")
        s = dc.sample(".", "r1_qualification", 0, 10)
        self.assertEqual(s["total"], r1["records"])

    def test_export_paths_exist_and_limited_lines(self):
        for name in Datasets:
            with self.subTest(dataset=name):
                path, filename, count = dc.export_path(".", name)
                self.assertTrue(path.is_file())
                self.assertEqual(filename, path.name)
                self.assertGreater(count, 0)
                lines = list(dc.iter_lines(path, 3))
                self.assertEqual(len(lines), 3)
                self.assertTrue(all(line.endswith(b"\n") for line in lines))

    def test_unlimited_iter_is_bounded_by_file(self):
        path, _, _ = dc.export_path(".", "evidence_qa")  # 97 行
        self.assertEqual(len(list(dc.iter_lines(path, 0))), 97)


if __name__ == "__main__":
    unittest.main()
