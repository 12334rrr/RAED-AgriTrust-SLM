"""Failure-driven tests for the R1 active-pointer fail-closed guard.

Regression for a real defect: the frozen producer's active() returns only a
path, so tampering with the pointer's manifest SHA-256 was accepted by both
CLI and HTTP. The guard verifies the pointer binding before any consumer opens
the release, without editing the frozen producer source.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from raed_agritrust import r1_active_guard as guard
from raed_agritrust.data_completion import binding, dump

ROOT = Path(__file__).resolve().parents[1]
REQUIRES_PROCESSED = unittest.skipUnless(
    (ROOT / 'data/processed/r1-auto-qualification').is_dir(),
    'local processed R1 release is not checked into the repository',
)


class GuardTests(unittest.TestCase):
    def fixture(self, root):
        (root / 'data/manifests').mkdir(parents=True)
        (root / 'data/processed/r1').mkdir(parents=True)
        manifest = root / 'data/processed/r1/manifest.json'
        dump(manifest, {'schema_version': 'r1-auto-qualification-v1'})
        ref = binding(root, manifest)
        dump(root / guard.POINTER,
             dict(schema_version=guard.SCHEMA, manifest=ref))
        return ref

    def test_valid_pointer_returns_bound_reference(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            self.assertEqual(guard.checked_ref(root), ref)

    def test_tampered_sha256_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            bad = dict(ref, sha256='0' * 64)
            dump(root / guard.POINTER, dict(schema_version=guard.SCHEMA, manifest=bad))
            with self.assertRaises(ValueError):
                guard.checked_ref(root)

    def test_tampered_bytes_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            bad = dict(ref, bytes=ref['bytes'] + 1)
            dump(root / guard.POINTER, dict(schema_version=guard.SCHEMA, manifest=bad))
            with self.assertRaises(ValueError):
                guard.checked_ref(root)

    def test_tampered_mtime_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            bad = dict(ref, mtime_ns=1)
            dump(root / guard.POINTER, dict(schema_version=guard.SCHEMA, manifest=bad))
            with self.assertRaises(ValueError):
                guard.checked_ref(root)

    def test_wrong_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            dump(root / guard.POINTER, dict(schema_version='other', manifest=ref))
            with self.assertRaises(ValueError):
                guard.checked_ref(root)

    def test_missing_pointer_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                guard.checked_ref(Path(d))

    def test_malformed_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.fixture(root)
            dump(root / guard.POINTER,
                 dict(schema_version=guard.SCHEMA, manifest=dict(path='x')))
            with self.assertRaises(ValueError):
                guard.checked_ref(root)

    def test_open_qualification_passes_verified_reference(self):
        with tempfile.TemporaryDirectory() as d, \
             patch('raed_agritrust.r1_auto_qualification.Qualification') as fake:
            root = Path(d)
            ref = self.fixture(root)
            guard.open_qualification(root)
            args = fake.call_args[0]
            self.assertEqual(args[0], root.resolve())
            self.assertEqual(args[1], ref)

    @REQUIRES_PROCESSED
    def test_real_project_pointer_passes_and_frozen_producer_is_untouched(self):
        from raed_agritrust.data_pipeline.contract import file_hash
        ref = guard.checked_ref(ROOT)
        self.assertEqual(ref['path'],
                         'data/processed/r1-auto-qualification/'
                         'r1-auto-qualification-20261105-02/manifest.json')
        frozen = json.loads((ROOT / ref['path']).read_text())
        self.assertEqual(file_hash(ROOT / 'src/raed_agritrust/r1_auto_qualification.py'),
                         frozen['producer']['sha256'])


if __name__ == '__main__':
    unittest.main()
