"""A safe child must not expose a quarantined span through parent context."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from raed_agritrust.reference_safety import check, VERSION
from raed_agritrust.data_pipeline.store import Store


class ExpandedSafetyTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        (self.root/'manifest.json').write_text(json.dumps(dict(safety_extension=dict(version=VERSION,quarantined_ids=['risk']))))
        (self.root/'excluded.jsonl').write_text('{"chunk_id":"risk"}\n')
        (self.root/'records.jsonl').write_text('{"chunk_id":"safe","text":"农业机械用于耕作。"}\n')
        self.context('农业机械用于耕作。')
        p=patch('raed_agritrust.reference_safety.verify_release',return_value=dict(records=1));p.start();self.addCleanup(p.stop)

    def context(self,text):
        db=sqlite3.connect(self.root/'library.sqlite');db.execute('CREATE TABLE IF NOT EXISTS contexts(payload)');db.execute('DELETE FROM contexts');db.execute('INSERT INTO contexts VALUES(?)',(Store.pack(dict(segments=[dict(text=text)])),));db.commit();db.close()

    def test_excluded_context_is_checked_separately_from_safe_child(self):
        self.assertEqual(check(self.root,self.root/'manifest.json')['remaining_records'],1)
        self.context('农业机械用于耕作。另有農藥及甲醛处理。')
        with self.assertRaisesRegex(ValueError,'parent context'):check(self.root,self.root/'manifest.json')

    def test_missing_exclusion_or_unsafe_child_refuses(self):
        (self.root/'excluded.jsonl').write_text('')
        with self.assertRaisesRegex(ValueError,'membership'):check(self.root,self.root/'manifest.json')
        (self.root/'excluded.jsonl').write_text('{"chunk_id":"risk"}\n')
        (self.root/'records.jsonl').write_text('{"chunk_id":"safe","text":"殺蟲劑使用。"}\n')
        with self.assertRaisesRegex(ValueError,'leaked back'):check(self.root,self.root/'manifest.json')


if __name__=='__main__':unittest.main()
