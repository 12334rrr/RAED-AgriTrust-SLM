"""Active-corpus browsing must preserve the exact published records and version."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from raed_agritrust.dashboard.data import DashboardError
from raed_agritrust.dashboard.global_index import current, records_page
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.store import Store


class CurrentCorpusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = 'synthetic-current-index'
        self.base = self.root / 'data/processed/acquisition-release' / self.run
        self.base.mkdir(parents=True)
        self.lookup = self.base / 'lookup.sqlite'
        self.rows = [dict(chunk_id=f'{n:064x}', text=f'Synthetic farm text {n} <script>data only</script>',
                          source_hash='f'*64, char_start=10, char_end=80,
                          license='CC0-1.0', split='test', rights_decision_ref='a'*64,
                          source_attribution={'title':'Synthetic fixture'}, human_review_performed=False)
                     for n in range(1,4)]
        with sqlite3.connect(self.lookup) as db:
            db.execute('CREATE TABLE chunks(id TEXT PRIMARY KEY,payload BLOB NOT NULL)')
            db.executemany('INSERT INTO chunks VALUES(?,?)',[(row['chunk_id'],Store.pack(row))for row in self.rows])
        self.manifest = dict(schema_version='consolidated-index-release-v1',output_id=self.run,
                             index_eligible_chunks=3,cohort_count=1,indexed_id_coverage=1.0,
                             retained_by_cohort={'synthetic-leaf':3},corpus_sha256='b'*64,
                             lookup_sha256=file_hash(self.lookup),at='2026-10-28T00:00:00Z')
        payload=json.dumps(self.manifest)
        (self.base/'consumption.json').write_text(payload)
        mp=self.root/'data/manifests'/self.run/'consumption.json';mp.parent.mkdir(parents=True);mp.write_text(payload)
        self.pointer=self.root/'data/manifests/active-consolidated-index.json'
        self.pointer.write_text(json.dumps(dict(run_id=self.run,consumption_path=str(mp.relative_to(self.root)),consumption_sha256=file_hash(mp))))

    def test_paging_preserves_original_fields_without_touching_published_database(self):
        before=file_hash(self.lookup)
        first=records_page(self.root,limit=2,expected_run=self.run)
        self.assertEqual([x['record']for x in first['items']],self.rows[:2])
        self.assertEqual(first['next_cursor'],2)
        last=records_page(self.root,after=first['next_cursor'],limit=2,expected_run=self.run)
        self.assertEqual([x['record']for x in last['items']],self.rows[2:])
        self.assertIsNone(last['next_cursor'])
        self.assertEqual(file_hash(self.lookup),before)
        self.assertEqual(first['formal_R1'],0)
        self.assertEqual(current(self.root)['cohorts'],{'synthetic-leaf':3})

    def test_old_cursor_cannot_silently_read_a_different_active_version(self):
        with self.assertRaisesRegex(DashboardError,'版本已更新'):
            records_page(self.root,expected_run='synthetic-old-index')

    def test_changed_lookup_is_rejected_before_any_text_is_returned(self):
        with sqlite3.connect(self.lookup)as db:
            db.execute('DELETE FROM chunks WHERE id=?',(self.rows[0]['chunk_id'],))
        with self.assertRaisesRegex(ValueError,'lookup changed'):
            records_page(self.root)

    def test_missing_active_release_is_explicit_and_limits_fail_closed(self):
        self.pointer.unlink()
        self.assertEqual(records_page(self.root)['status'],'not_ready')
        for after,limit in ((-1,10),(2**63,10),(0,0),(0,21),(True,10)):
            with self.assertRaises(DashboardError):records_page(self.root,after,limit)


if __name__=='__main__':unittest.main()
