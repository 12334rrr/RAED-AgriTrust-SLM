"""Regression coverage for the cross-product split closure."""
import io
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_preparation_leakage import SCHEMA, disposition, compare_bands
from advance_preparation_leakage import added_sources
from build_r1_source_inventory import SCHEMA as INVENTORY_SCHEMA, deduplicate
from extend_agris_pmc_split_audit import compare_added
from publish_preparation_split_exclusions import export
from run_r1_agris_pmc_review import reviewed_scope
from raed_agritrust.data_pipeline.contract import text_hash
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

    def test_incremental_audit_requires_exact_prior_sources_and_reservations(self):
        old_sources = [dict(origin='baseline', file={'sha256': 'a'})]
        prior = dict(sources=old_sources, last_wave=24, reserved=['heldout'], pesticide_snapshot='hse')
        new_sources = [dict(origin=f'pmc-025-{kind}', file={}) for kind in ('candidates', 'quarantine')]
        new = dict(prior, sources=old_sources + new_sources, last_wave=25)
        self.assertEqual(added_sources(prior, new), new_sources)
        with self.assertRaisesRegex(ValueError, 'exact subset'):
            added_sources(prior, dict(new, reserved=[]))
        with self.assertRaisesRegex(ValueError, 'exact subset'):
            added_sources(prior, dict(new, sources=[dict(origin='baseline', file={'sha256': 'b'}), *new_sources]))

    def test_added_lexical_edges_preserve_old_edges_and_reclose_old_families(self):
        text = 'A field crop study reported soil and root properties across the treatment plots'
        values = tokens(text)
        fingerprint = signature(shingles(values, 3))
        for number, split in ((1, 'train'), (2, 'train'), (3, 'test')):
            self.insert(number, str(number), split, str(number))
            self.db.execute('UPDATE observations SET signature=?,token_data=?,protected=? WHERE n=?',
                            (fingerprint.to_bytes(8, 'big'), zlib.compress(json.dumps(values).encode()), 'same', number))
            self.db.executemany('INSERT INTO bands VALUES(?,?,?)',
                                ((band, band_value(fingerprint, band), number) for band in range(4)))
        self.db.execute('INSERT INTO edges VALUES(1,2,0,1,1,0)')
        for _ in range(2):
            compare_added(self.db, 2)
        self.assertEqual(self.db.execute('SELECT left_n,right_n FROM edges ORDER BY left_n,right_n').fetchall(),
                         [(1, 2), (1, 3), (2, 3)])
        self.assertEqual(disposition(self.db), {'quarantine_cross_split_component': 3})

    def test_agris_review_scope_excludes_repeat_text_and_keeps_byte_coordinates(self):
        self.insert(1, 'existing', 'train', text_hash('Repeated observation'))
        self.insert(2, 'new', 'train', text_hash('Repeated observation'))
        self.insert(3, 'new', 'train', text_hash('Independent observation'))
        self.db.execute("UPDATE observations SET origin='batch-candidates' WHERE n>1")
        disposition(self.db)
        rows = [dict(record=dict(chunk_id=str(i), source_family='new', split='train', text=body))
                for i, body in ((2, 'Repeated observation'), (3, 'Independent observation'))]
        lines = [(json.dumps(row) + '\n').encode() for row in rows]
        admitted, summary = list(reviewed_scope(self.db, 'batch', io.BytesIO(b''.join(lines))))
        self.assertEqual(admitted[:4], ('3', 'batch-candidates', len(lines[0]), len(lines[1])))
        self.assertEqual(summary, {'exact_duplicate': 1, 'pending_original_admission': 1})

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


class SourceInventoryTests(unittest.TestCase):
    def test_exact_and_lexical_dedup_keep_only_direct_links_and_hold_condition_conflicts(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(INVENTORY_SCHEMA)
        db.executescript("""
            ATTACH ':memory:' AS frozen;
            CREATE TABLE frozen.observations(n INTEGER PRIMARY KEY,exact TEXT);
            CREATE TABLE frozen.edges(left_n INTEGER,right_n INTEGER,conditional_difference INTEGER);
        """)
        exact_keys = ('a', 'a', 'b', 'c', 'd', 'e')
        for ordinal, key in enumerate(exact_keys, 1):
            db.execute('INSERT INTO frozen.observations VALUES(?,?)', (ordinal, key))
            db.execute("""INSERT INTO items VALUES (?, 'baseline', ?, 'source', 'pmc', 'CC-BY-4.0',
                       'en', ?, 0, 10, 'checksum', 'semantic_review_pending', 'local', NULL)""",
                       (ordinal, f'id-{ordinal}', key))
        db.executemany('INSERT INTO frozen.edges VALUES(?,?,?)', [(2, 3, 0), (3, 4, 0), (5, 6, 1)])

        deduplicate(db)

        self.assertEqual(db.execute('SELECT disposition,linked_chunk FROM items ORDER BY ordinal').fetchall(), [
            ('semantic_review_pending', None),
            ('exact_duplicate', 'id-1'),
            ('lexical_duplicate', 'id-1'),
            ('semantic_review_pending', None),
            ('condition_conflict_review', None),
            ('condition_conflict_review', None),
        ])
