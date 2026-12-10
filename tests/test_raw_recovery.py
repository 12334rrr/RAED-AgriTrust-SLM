import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from raed_agritrust.raw_recovery import _origin_groups, pmc_objects, unpack_raw_members, verify_frozen


class FrozenRawRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.directory = self.root / "configs/acquisition/pmc-frozen-20261211"
        self.directory.mkdir(parents=True)
        (self.directory.parent / "dashboard-raw-coverage.json").write_text(json.dumps({
            "physical_manifest_sha256": "a" * 64,
        }))

    def write_lock(self, path, key, license_code):
        sha256 = "b" * 64
        md5 = "c" * 32
        body = f"{path}\t42\t{sha256}\t{key}\t{md5}\t{license_code}\n".encode()
        lock = self.directory / "objects.tsv"
        lock.write_bytes(body)
        (self.directory / "receipt.json").write_text(json.dumps({
            "baseline_sha256": "a" * 64, "lock_sha256": hashlib.sha256(body).hexdigest(),
            "inventory_release": "test-release", "objects": 1, "bytes": 42,
        }))
        return lock

    def test_replays_pinned_article_with_only_download_permission(self):
        self.write_lock("data/raw/external/pmc/run/xml/PMC123.2.xml", "PMC123.2/PMC123.2.xml", "CC BY")
        _, objects = pmc_objects(self.root)
        obj, = objects
        self.assertEqual(obj["expected_sha256"], "b" * 64)
        self.assertEqual(obj["expected_bytes"], 42)
        self.assertEqual(obj["expected_md5"], "c" * 32)
        self.assertEqual(obj["format"], "jats")
        self.assertEqual(obj["rights"]["download"], "yes")
        self.assertEqual(obj["rights"]["redistribute"], "unknown")

    def test_rejects_article_with_version_path_or_license_outside_scope(self):
        path = "data/raw/external/pmc/run/xml/PMC123.2.xml"
        for key, license_code in (("PMC123.1/PMC123.2.xml", "CC0"), ("PMC123.2/PMC123.2.xml", "-")):
            with self.subTest(key=key, license_code=license_code):
                self.write_lock(path, key, license_code)
                with self.assertRaises(ValueError):
                    pmc_objects(self.root)

    def test_refuses_edited_lock_before_loading_targets(self):
        lock = self.write_lock("data/raw/external/pmc/run/metadata/PMC123.2.json", "metadata/PMC123.2.json", "-")
        lock.write_text(lock.read_text().replace("\t42\t", "\t43\t"))
        with self.assertRaisesRegex(ValueError, "frozen receipt"):
            pmc_objects(self.root)

    def test_serializes_queues_with_a_shared_redirect_host(self):
        alpha = {"allowed_hosts": ["alpha.invalid", "shared.invalid"]}
        beta = {"allowed_hosts": ["beta.invalid", "shared.invalid"]}
        gamma = {"allowed_hosts": ["gamma.invalid"]}
        groups = _origin_groups({"alpha.invalid": [alpha], "beta.invalid": [beta],
                                 "gamma.invalid": [gamma]})
        self.assertIn([beta, alpha], groups)
        self.assertIn([gamma], groups)

    def test_empty_archive_member_is_restored_and_independently_verified(self):
        archive = self.root / "data/raw/project.tar.gz"
        archive.parent.mkdir(parents=True)
        with tarfile.open(archive, mode="w:gz") as output:
            output.addfile(tarfile.TarInfo("project/empty.txt"))
        entry = {"path": "data/raw/project/empty.txt", "expected_bytes": 0, "max_bytes": 0,
                 "expected_sha256": hashlib.sha256(b"").hexdigest(), "dataset": "project",
                 "object_id": "empty", "source_id": "project", "member_of": "data/raw/project.tar.gz"}
        archive_spec = {"path": entry["member_of"], "expected_bytes": archive.stat().st_size,
                        "expected_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                        "dashboard_version": "test", "url": "https://example.invalid/archive.tar.gz"}
        unpack_raw_members(self.root, {"archive": archive_spec, "members": [entry]})
        self.assertEqual((self.root / entry["path"]).read_bytes(), b"")
        self.assertTrue(verify_frozen(self.root, {"objects": [entry]})["ok"])
