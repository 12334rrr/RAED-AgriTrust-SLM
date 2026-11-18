"""Regression coverage for the cross-product split closure."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_preparation_leakage import SCHEMA, disposition, compare_bands
from publish_preparation_split_exclusions import export
from raed_agritrust.near_duplicate_audit import band_value, shingles, signature, tokens


class PreparationLeakageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)

    def insert(self, number, family, split, exact, doi=None, reserved=False):
        self.db.execute(
            'INSERT INTO observations(n,origin,item,chunk,family,split_group,split,exact,doi,reserved) '
            'VALUES(?,?,?,?,?,?,?,?,?,?)',
            (number, 'fixture', str(number), str(number), family, family, split, exact, doi, reserved))

    def get_verdicts(self):
        return dict(self.db.execute('SELECT n,verdict FROM disposition'))

    def test_exact_bridge_keeps_the_entire_article_family_out(self):
        self.insert(1, 'article-a', 'train', 'shared')
        self.insert(2, 'article-a', 'train', 'different')
        self.insert(3, 'translation', 'test', 'shared')
        self.insert(4, 'unrelated', 'train', 'standalone')
        disposition(self.db)
        self.assertEqual(self.get_verdicts(), {
            1: 'quarantine_cross_split_component', 2: 'quarantine_cross_split_component',
            3: 'quarantine_cross_split_component', 4: 'no_linked_split_conflict_detected',
        })

    def test_reserved_and_doi_edges_propagate_across_local_family_ids(self):
        self.insert(1, 'old', 'train', 'text1', '10.1234/example', True)
        self.insert(2, 'new', 'train', 'text2', '10.1234/example')
        self.insert(3, 'new', 'train', 'text3')
        self.assertEqual(disposition(self.db), {'quarantine_reserved_family_component': 3})

    def test_band_checkpoint_replay_does_not_repeat_edges(self):
        text = 'A novel crop study observed distinct soil and root properties across the field trial plots'
        values = tokens(text)
        key = signature(shingles(values, 3))
        for number, split in ((1, 'test'), (2, 'train')):
            self.insert(number, str(number), split, str(number))
            self.db.execute('UPDATE observations SET signature=?,token_data=?,protected=? WHERE n=?',
                            (key.to_bytes(8, 'big'), zlib.compress(json.dumps(values).encode()), 'same', number))
            self.db.executemany('INSERT INTO bands VALUES(?,?,?)',
                                [(band, band_value(key, band), number) for band in range(4)])
        for _ in range(2):
            compare_bands(self.db, lambda *args, **kwargs: None)
        self.assertEqual(self.db.execute('SELECT left_n,right_n FROM edges').fetchall(), [(1, 2)])
        self.assertEqual(disposition(self.db), {'quarantine_cross_split_component': 2})

    def test_export_requires_all_audit_members_and_retains_conflicts(self):
        self.insert(1, 'old', 'train', 'associated')
        self.insert(2, 'new', 'test', 'associated')
        self.insert(3, 'other', 'dev', 'standalone')
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            with self.assertRaisesRegex(ValueError, 'do not cover'):
                export(self.db, out)
            disposition(self.db)
            report = export(self.db, out)
            self.assertEqual((report['audited'], report['excluded']), (3, 2))
            rows = list(map(json.loads, (out / 'exclusions.jsonl').read_text().splitlines()))
            self.assertEqual({row['item_id'] for row in rows}, {'1', '2'})
