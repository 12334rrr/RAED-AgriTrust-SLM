from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from raed_agritrust.dashboard.data import Snapshot,DashboardError
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.store import Store


class FullRecordTests(unittest.TestCase):
    def fixture(self,record):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);path=Path(temp.name)/'state.sqlite'
        with sqlite3.connect(path)as db:db.execute('CREATE TABLE records(rid TEXT PRIMARY KEY,payload BLOB)');db.execute('INSERT INTO records VALUES(?,?)',('a'*64,Store.pack(record)))
        return SimpleNamespace(database=path,raw=SimpleNamespace(origin=lambda locator:None))

    def test_full_record_preserves_long_fields_and_arrays_without_mutating_source(self):
        record=dict(content={'text':'Start '+('农业🌱 '*10000)+' Last sentence.'},metadata={'references':list(range(150))})
        fixture=self.fixture(record);before=file_hash(fixture.database)
        preview=Snapshot.record_detail(fixture,'a'*64);full=Snapshot.record_detail(fixture,'a'*64,True)
        self.assertEqual(full['record'],record);self.assertTrue(full['full_record']);self.assertIsNone(full['field_character_limit'])
        self.assertIn('已截断',preview['record']['content']['text']);self.assertEqual(len(preview['record']['metadata']['references']),100)
        self.assertEqual(file_hash(fixture.database),before)

    def test_full_request_has_a_separate_finite_decompression_budget(self):
        record=dict(content={'text':'x'*(3*1024*1024)})
        fixture=self.fixture(record)
        with self.assertRaises(DashboardError):Snapshot.record_detail(fixture,'a'*64)
        self.assertEqual(Snapshot.record_detail(fixture,'a'*64,True)['record'],record)


if __name__=='__main__':unittest.main()
