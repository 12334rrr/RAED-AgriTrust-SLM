import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from raed_agritrust.evidence import record_session, verify_manifest


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        repo = Path(__file__).resolve().parents[1]
        scratch = (repo / ".cache/test-tmp").resolve()
        if not scratch.is_relative_to(repo):
            raise ValueError("Test scratch directory must stay inside the repository")
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "dialogue.md").write_text("用户：建立可复现项目。\n", encoding="utf-8")

    def record(self):
        return record_session(self.root, "2026-10-05-test", ["dialogue.md"])

    def verify(self, path):
        return verify_manifest(self.root, path.relative_to(self.root).as_posix())

    def test_archive_survives_future_source_edits(self):
        path = self.record()
        (self.root / "dialogue.md").write_text("后来编辑", encoding="utf-8")
        self.assertEqual(self.verify(path), 1)

    def test_detects_tampered_evidence(self):
        path = self.record()
        manifest = json.loads(path.read_text(encoding="utf-8"))
        archived = self.root / manifest["artifacts"][0]["archive_path"]
        archived.write_text("modified", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.verify(path)

    def test_will_not_overwrite_previous_session(self):
        self.record()
        with self.assertRaises(FileExistsError):
            self.record()

    def test_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            record_session(self.root, "2026-10-05-test", ["../outside.txt"])

    def test_rejects_manifest_path_traversal(self):
        path = self.record()
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["artifacts"][0]["archive_path"] = "../outside.txt"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.verify(path)

    def test_blocks_common_credentials(self):
        (self.root / "dialogue.md").write_text("-----BEGIN PRIVATE KEY-----", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.record()
        self.assertFalse((self.root / "docs").exists())

    def test_invalid_session_id(self):
        with self.assertRaises(ValueError):
            record_session(self.root, "../../escape", ["dialogue.md"])

    def test_git_staging_preserves_snapshot_bytes_with_autocrlf(self):
        original = "用户可见记录\r\n第二行\r\n".encode("utf-8")
        (self.root / "dialogue.md").write_bytes(original)
        attrs = Path(__file__).resolve().parents[1] / ".gitattributes"
        (self.root / ".gitattributes").write_bytes(attrs.read_bytes())
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, capture_output=True)
        path = self.record()
        manifest = json.loads(path.read_text(encoding="utf-8"))
        archived = manifest["artifacts"][0]["archive_path"]
        subprocess.run(["git", "-c", "core.autocrlf=true", "add", ".gitattributes", "docs"],
                       cwd=self.root, check=True, capture_output=True)
        staged = subprocess.run(["git", "show", f":{archived}"], cwd=self.root,
                                check=True, capture_output=True).stdout
        self.assertEqual(staged, original)


if __name__ == "__main__":
    unittest.main()
