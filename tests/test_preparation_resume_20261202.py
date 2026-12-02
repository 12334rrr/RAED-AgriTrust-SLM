import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import recover_pmc_disk_gaps as disk
import run_r3_parallel_preparation as qa


class ParallelPreparationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(qa.SCHEMA + """
            CREATE TABLE jobs(id TEXT PRIMARY KEY,state TEXT,result TEXT,question_hash TEXT);
            CREATE TABLE seen_questions(hash TEXT PRIMARY KEY,id TEXT);
        """)
        self.db.executemany("INSERT INTO jobs VALUES(?,'pending',NULL,NULL)",
                            ((f'r{i:02}',) for i in range(50)))
        self.db.commit()

    def test_parallel_packets_have_stable_disjoint_resume_membership(self):
        packets = qa.plan(self.db)
        self.assertEqual(packets, qa.plan(self.db))
        first, second = (json.loads(row[1]) for row in packets)
        self.assertEqual((len(first), len(second)), (24, 24))
        self.assertFalse(set(first) & set(second))

    def test_commit_serializes_duplicate_question_across_the_two_packets(self):
        for key, members, _ in qa.plan(self.db):
            ids = json.loads(members)
            accepted = dict(id=ids[0], question='What was measured in the field?')
            judge = dict(supported=True, agricultural=True, decision_valid=True)
            qa.commit_packet(self.db, key, ([accepted], [(dict(id=cid), 'fixture') for cid in ids[1:]],
                                          {ids[0]: judge}))
        self.assertEqual(self.db.execute('SELECT state,count(*) FROM jobs GROUP BY state').fetchall(),
                         [(qa.SUPPORTED, 1), ('pending', 2), ('quarantine', 47)])


class DiskGapTests(unittest.TestCase):
    def test_only_untransferred_disk_blocks_are_requeued(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wave = root / 'fixture'
            wave.mkdir()
            path = wave / '_queue.sqlite'
            with sqlite3.connect(path) as db:
                db.executescript("""CREATE TABLE object(id TEXT,state TEXT,next_retry REAL,error TEXT,attempts INTEGER);
                    CREATE TABLE attempt(object_id TEXT,error TEXT,http INTEGER,bytes INTEGER);""")
                db.executemany("INSERT INTO object VALUES(?,'blocked_by_resource',99,?,2)",
                               [('untransferred', disk.DISK_ERROR), ('responded', disk.DISK_ERROR)])
                db.executemany('INSERT INTO attempt VALUES(?,?,?,?)', [
                    ('untransferred', disk.DISK_ERROR, None, 0), ('untransferred', 'HTTP 503', 503, 0),
                    ('responded', disk.DISK_ERROR, 200, 12)])
            with patch.object(disk, 'INTERIM', root):
                self.assertEqual(disk.requeue({'run_id': 'fixture'}), 1)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT id,state,attempts FROM object ORDER BY id').fetchall(),
                    [('responded', 'blocked_by_resource', 2), ('untransferred', 'queued', 1)])
                self.assertEqual(db.execute('SELECT count(*) FROM attempt').fetchone()[0], 3)
