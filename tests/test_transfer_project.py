"""Meaningful roundtrip, authenticated tampering and extraction boundaries."""
import contextlib
import hashlib
import hmac
import importlib.util
import io
import json
from pathlib import Path
import os
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("transfer_project", ROOT / "scripts/transfer_project.py")
transfer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(transfer)


@unittest.skipUnless(importlib.util.find_spec("cryptography") and importlib.util.find_spec("zstandard"),
                     "Optional transfer dependencies are not installed.")
class TransferTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / "outputs/migration-tests"
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.base = Path(self.temp.name)
        self.project, self.bundle, self.key = self.base / "project", self.base / "bundle", self.base / "transfer.key"
        self.project.mkdir()
        (self.project / ".env").write_bytes(b"FIXTURE_VALUE=not-a-real-credential\r\n")
        (self.project / "data/中文/empty").mkdir(parents=True)
        self.binary = os.urandom(12000)
        (self.project / "data/中文/binary.bin").write_bytes(self.binary)
        (self.project / "untracked.py").write_text("# preserve untracked work\n", encoding="utf-8")
        (self.project / "outputs/migration/old").mkdir(parents=True)
        (self.project / "outputs/migration/old/not-recursive.txt").write_bytes(b"old archive")

    def tearDown(self):
        self.assertTrue(self.base.resolve().is_relative_to((ROOT / "outputs/migration-tests").resolve()))
        self.temp.cleanup()

    def create(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return transfer.pack(self.project, self.bundle, self.key, volume_bytes=4096,
                                 progress_seconds=999999)

    def test_roundtrip_secrets_binary_untracked_empty_dirs_and_mtime(self):
        expected_time = (self.project / ".env").stat().st_mtime_ns
        obj = self.create()
        self.assertGreater(len(obj["parts"]), 1)
        target = self.base / "restored"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(transfer.verify(self.bundle, self.key)["files"], 3)
            result = transfer.restore(self.bundle, self.key, target)
        self.assertTrue(result["env_verified"])
        self.assertEqual((target / ".env").read_bytes(), b"FIXTURE_VALUE=not-a-real-credential\r\n")
        self.assertEqual((target / ".env").stat().st_mtime_ns, expected_time)
        self.assertEqual((target / "data/中文/binary.bin").read_bytes(), self.binary)
        self.assertTrue((target / "data/中文/empty").is_dir())
        self.assertTrue((target / "untracked.py").is_file())
        self.assertFalse((target / "outputs/migration/old/not-recursive.txt").exists())
        self.assertFalse((target / "transfer.key").exists())
        self.assertTrue((self.project / ".env").is_file())

    def test_wrong_key_does_not_create_restore_directory(self):
        self.create()
        wrong = self.base / "wrong.key"
        wrong.write_bytes(os.urandom(32))
        target = self.base / "restored"
        with self.assertRaises(ValueError):
            transfer.restore(self.bundle, wrong, target)
        self.assertFalse(target.exists())
        self.assertFalse(list(self.base.glob("_restore-*")))

    def test_authenticated_manifest_rejects_reordering_and_truncation(self):
        self.create()
        p = self.bundle / "transfer.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["parts"].reverse()
        transfer.atomic_json(p, obj)
        with self.assertRaises(ValueError):
            transfer.load_bundle(self.bundle, self.key)

    def test_ciphertext_tamper_rejected_before_plaintext_restore(self):
        self.create()
        obj = json.loads((self.bundle / "transfer.json").read_text(encoding="utf-8"))
        p = self.bundle / obj["parts"][0]["name"]
        raw = bytearray(p.read_bytes())
        raw[-20] ^= 1
        p.write_bytes(raw)
        # Update outer hashes with a known test key, so the GCM tag itself
        # (rather than only the manifest HMAC) must reject the corruption.
        obj["parts"][0]["sha256"] = hashlib.sha256(raw).hexdigest()
        _, mac = transfer.keys(self.key.read_bytes(), obj["bundle_id"])
        unsigned = {k: v for k, v in obj.items() if k != "manifest_hmac_sha256"}
        obj["manifest_hmac_sha256"] = hmac.new(mac, transfer.canonical(unsigned), hashlib.sha256).hexdigest()
        transfer.atomic_json(self.bundle / "transfer.json", obj)
        target = self.base / "restored"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(Exception):
            transfer.restore(self.bundle, self.key, target)
        self.assertFalse(target.exists())
        self.assertFalse(list(self.base.glob("_restore-*")))

    def test_missing_volume_and_existing_target_are_not_overwritten(self):
        obj = self.create()
        target = self.base / "existing"
        target.mkdir()
        (target / "keep.txt").write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            transfer.restore(self.bundle, self.key, target)
        self.assertEqual((target / "keep.txt").read_bytes(), b"keep")
        (self.bundle / obj["parts"][-1]["name"]).unlink()
        with self.assertRaises(ValueError):
            transfer.load_bundle(self.bundle, self.key)

    def test_key_cannot_be_put_inside_bundle_or_payload(self):
        with self.assertRaises(ValueError):
            transfer.pack(self.project, self.bundle, self.bundle / "transfer.key")
        with self.assertRaises(ValueError):
            transfer.pack(self.project, self.bundle, self.project / "unsafe.key")
        self.assertFalse((self.project / "unsafe.key").exists())

    def test_path_and_volume_bounds(self):
        for name in ("../outside", "/absolute", "project/../../outside", "project\\outside", "C:/outside"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                transfer.safe_relative(name)
        with self.assertRaises(ValueError):
            transfer.VolumeWriter(self.base, os.urandom(32), "a" * 32, 64 * 1024 ** 3)

    def test_authenticated_tar_path_escape_is_rejected(self):
        import zstandard
        self.bundle.mkdir()
        self.key.write_bytes(os.urandom(32))
        bundle_id = "b" * 32
        sink = transfer.VolumeWriter(self.bundle, self.key.read_bytes(), bundle_id, 4096)
        buffer = io.BytesIO()
        with tarfile.open(mode="w", fileobj=buffer) as archive:
            info = tarfile.TarInfo("project/../escape.txt")
            info.size = 1
            archive.addfile(info, io.BytesIO(b"x"))
        sink.write(zstandard.ZstdCompressor().compress(buffer.getvalue()))
        sink.finish()
        obj = {"format": transfer.FORMAT, "bundle_id": bundle_id, "files": 1,
               "source_bytes": 1, "env_included": True, "parts": sink.parts}
        obj["manifest_hmac_sha256"] = hmac.new(sink.mac_key, transfer.canonical(obj), hashlib.sha256).hexdigest()
        transfer.atomic_json(self.bundle / "transfer.json", obj)
        target = self.base / "restored"
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            transfer.restore(self.bundle, self.key, target)
        self.assertFalse(target.exists())
        self.assertFalse((self.base / "escape.txt").exists())
        self.assertFalse(list(self.base.glob("_restore-*")))

    def test_environment_urls_strip_credentials_and_signed_parameters(self):
        spec = importlib.util.spec_from_file_location(
            "capture_transfer_environment", ROOT / "scripts/capture_transfer_environment.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        value = "https://fixture-user:fixture-password@example.invalid/t/fixture-token/win-64/pkg.conda?fixture=1"
        self.assertEqual(module.public_url(value), "https://example.invalid/win-64/pkg.conda")


if __name__ == "__main__":
    unittest.main()
