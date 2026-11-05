"""Regression tests that call the *real* candidate mask, not a SQL replica.

The frozen ``topic_scope.apply_candidate_mask`` is broken by a shadowed
``verify`` name; ``topic_scope_mask`` is the versioned adapter used by the
dashboard. These tests build real hash-bound topic-scope fixtures so a
binding-resolution regression fails the suite instead of silently serving
unmasked candidates.
"""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from raed_agritrust import topic_scope as ts
from raed_agritrust import topic_scope_mask as mask
from raed_agritrust.data_completion import binding, dump


class FakeView:
    def __init__(self, root, selected_db):
        self.root = root
        self.db = sqlite3.connect(selected_db)
        self.db.execute('CREATE TEMP VIEW selected AS SELECT * FROM main.selected')
        self.allowed = {'stale': 1}
        self.n = 5
        self.total_length = 50

    def close(self):
        self.db.close()


class TopicScopeMaskV2Tests(unittest.TestCase):
    def fixture(self, flag_ids=(1, 3)):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        sel = root / 'selection.sqlite'
        with sqlite3.connect(sel) as db:
            db.execute('CREATE TABLE selected(ordinal INTEGER,cid TEXT,pkey TEXT,row_sha TEXT,length INTEGER)')
            for i in range(5):
                db.execute('INSERT INTO selected VALUES(?,?,?,?,?)',
                           (i, f'{i:064x}', f'p{i}', f'r{i}', 10))
        flags = root / 'candidate-flags.sqlite'
        with sqlite3.connect(flags) as db:
            db.execute('CREATE TABLE flags(cid TEXT,pkey TEXT,row_sha TEXT,origin INTEGER,cohort TEXT,source_path TEXT,reason TEXT)')
            for i in flag_ids:
                db.execute('INSERT INTO flags VALUES(?,?,?,?,?,?,?)',
                           (f'{i:064x}', f'p{i}', f'r{i}', 0, 'c', 'x', 'topic_subject_scope_quarantine'))
        manifest_path = root / 'manifest.json'
        dump(manifest_path, dict(schema_version=ts.VERSION, formal_R1_granted=False,
                                 outputs=[binding(root, flags)]))
        return root, sel, binding(root, manifest_path), manifest_path, flags

    def test_mask_runs_before_count_and_excludes_flagged_members(self):
        root, sel, ref, _, _ = self.fixture()
        v = FakeView(root, sel)
        self.addCleanup(v.close)
        mask.apply_candidate_mask(v, ref)
        self.assertEqual(v.n, 3)
        self.assertEqual(v.total_length, 30)
        self.assertEqual(v.allowed, {})
        self.assertEqual([r[0] for r in v.db.execute('SELECT cid FROM selected ORDER BY ordinal')],
                         [f'{i:064x}' for i in (0, 2, 4)])

    def test_review_scope_shows_only_flag_members(self):
        root, sel, ref, _, _ = self.fixture()
        v = FakeView(root, sel)
        self.addCleanup(v.close)
        mask.apply_candidate_mask(v, ref, review=True)
        self.assertEqual(v.n, 2)
        self.assertEqual([r[0] for r in v.db.execute('SELECT cid FROM selected ORDER BY ordinal')],
                         [f'{i:064x}' for i in (1, 3)])

    def test_empty_flag_set_does_not_change_population(self):
        root, sel, ref, _, _ = self.fixture(flag_ids=())
        v = FakeView(root, sel)
        self.addCleanup(v.close)
        mask.apply_candidate_mask(v, ref)
        self.assertEqual(v.n, 5)
        self.assertEqual(v.total_length, 50)

    def test_tampered_manifest_is_rejected(self):
        root, sel, ref, manifest_path, _ = self.fixture()
        v = FakeView(root, sel)
        self.addCleanup(v.close)
        doc = json.loads(manifest_path.read_text())
        doc['formal_R1_granted'] = True
        dump(manifest_path, doc)
        with self.assertRaises(ValueError):
            mask.apply_candidate_mask(v, ref)

    def test_foreign_flag_is_rejected(self):
        root, sel, ref, _, flags = self.fixture()
        with sqlite3.connect(flags) as db:
            db.execute('INSERT INTO flags VALUES(?,?,?,?,?,?,?)',
                       ('f' * 64, 'unknown', 'unknown', 0, 'c', 'x', 'foreign'))
        # Bind the changed flag DB into the manifest, then verify fail-closed.
        manifest_path = root / 'manifest.json'
        doc = json.loads(manifest_path.read_text())
        doc['outputs'] = [binding(root, flags)]
        dump(manifest_path, doc)
        ref = binding(root, manifest_path)
        v = FakeView(root, sel)
        self.addCleanup(v.close)
        with self.assertRaises(ValueError):
            mask.apply_candidate_mask(v, ref)

    def test_missing_topic_pointer_fails_closed_in_dashboard(self):
        from unittest.mock import patch
        from raed_agritrust.dashboard import candidates
        from raed_agritrust.dashboard.data import DashboardError
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'data/manifests').mkdir(parents=True)
            fake = (None, {'output_id': 'fixture', 'selection_sha256': '0' * 64}, root)
            with patch.object(candidates, '_active', return_value=fake):
                with self.assertRaisesRegex(DashboardError, '主题范围版本未发布'):
                    candidates.records(root, 'engineering')


if __name__ == '__main__':
    unittest.main()
