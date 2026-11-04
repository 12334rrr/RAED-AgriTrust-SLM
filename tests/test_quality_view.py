"""Actual SQLite membership and BM25 statistics, not saved readiness counters."""
import json
import math
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust.auto_release.index_v2 import build_sharded_index, ShardedBM25Index
from raed_agritrust.data_completion import binding, dump
from raed_agritrust.data_pipeline.contract import digest, text_hash
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.selection_view import View
from raed_agritrust.quality_view import QualityView


class FixtureView(View):
    def __init__(self, root, rows):
        self.m={'output_id':'fixture'};self.rows=rows;self.allowed={}
        self.indexes={0:ShardedBM25Index(root/'index')}
        self.db=sqlite3.connect(':memory:')
        self.db.executescript('CREATE TABLE source(ordinal,cid,pkey,cohort,length,origin);CREATE TEMP VIEW selected AS SELECT * FROM source;CREATE TABLE metadata(pkey,payload);')
        self.db.execute('INSERT INTO metadata VALUES(?,?)',('p',Store.pack(dict(parent_chars=150))))
        lengths={cid:n for db in self.indexes[0]._connections() for cid,n in db.execute('SELECT chunk_id,length FROM docs')}
        for i,row in enumerate(rows.values()):self.db.execute('INSERT INTO source VALUES(?,?,?,?,?,?)',(i+1,row['chunk_id'],'p','cohort',lengths[row['chunk_id']],0))
        self.n=len(rows);self.total_length=sum(lengths.values())

    def get(self,cid):
        if self.db.execute('SELECT 1 FROM selected WHERE cid=?',(cid,)).fetchone()is None:raise ValueError('outside selected fixture')
        return self.rows[cid]

    def search(self,q,top_k=5):
        return super().search(q,top_k) if self.n else []

    def close(self):
        self.db.close()
        for index in self.indexes.values():index.close()


class QualityViewTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.rows={str(i):dict(chunk_id=str(i),doc_id='d',doc_version='fixture-parent',text=text,text_sha256=text_hash(text),char_start=i*80,char_end=i*80+len(text),language='en',split='train',source_id='s'+str(i))for i,text in enumerate(('wheat seed','wheat '*12,'wheat crop soil'))}
        corpus=self.root/'corpus.jsonl';corpus.write_text(''.join(json.dumps(r)+'\n'for r in self.rows.values()))
        build_sharded_index(corpus,self.root/'index',corpus_sha256=binding(self.root,corpus)['sha256'],n_shards=2,log=lambda _:None)
        out=self.root/'quality';out.mkdir();db=sqlite3.connect(out/'qualification.sqlite')
        db.executescript('CREATE TABLE chunks(cid,pkey,cohort,source_id,status,reasons,row_sha);CREATE TABLE sources(cohort,sid,proof);')
        for i,row in enumerate(self.rows.values()):
            db.execute('INSERT INTO chunks VALUES(?,?,?,?,?,?,?)',(row['chunk_id'],'p','cohort',row['source_id'],'quarantine'if i==1 else'pending_semantic_validation','["semantic_quality_not_reviewed"]',digest(row)))
            db.execute('INSERT INTO sources VALUES(?,?,?)',('cohort',row['source_id'],json.dumps(dict(permission=dict(purposes=dict(index=dict(eligible=True),train=dict(eligible=i==0)))))))
        db.commit();db.close()
        dump(out/'report.json',dict(counts=dict(scanned=3,pending_semantic_validation=2,quarantine=1),formal_R1=0))
        dump(out/'manifest.json',dict(schema_version='r1-quality-evidence-v1',inputs=[],outputs=[binding(self.root,out/'qualification.sqlite'),binding(self.root,out/'report.json')],source_snapshot='fixture',report=binding(self.root,out/'report.json')))
        p=self.root/'data/manifests';p.mkdir(parents=True);dump(p/'active-knowledge-quality.json',dict(manifest=binding(self.root,out/'manifest.json')))
        mocked=patch('raed_agritrust.quality_view.active_integrity_view',side_effect=lambda _:FixtureView(self.root,self.rows));mocked.start();self.addCleanup(mocked.stop)

    def test_quarantine_excluded_before_bm25_statistics_and_context(self):
        v=QualityView(self.root);self.addCleanup(v.close)
        j=v.page(v.view_id,'wheat');self.assertEqual({i['chunk_id']for i in j['items']},{'0','2'})
        # The quarantined document has twelve wheat occurrences and cannot
        # influence either DF, average length or the score of an admitted row.
        expected=math.log(1+(2-2+.5)/(2+.5))*2.2/(1+1.2*(.25+.75*2/2.5))
        score=next(r['score']for r in j['items']if r['chunk_id']=='0');self.assertAlmostEqual(score,expected)
        d=v.detail('0',v.view_id);self.assertEqual(set(d['context']['chunk_ids']),{'0','2'})
        self.assertFalse(d['admission']['formal_R1_qualified'])
        with self.assertRaises(ValueError):v.detail('1',v.view_id)

    def test_source_train_permission_does_not_override_quality_pending(self):
        v=QualityView(self.root,purpose='train');self.addCleanup(v.close)
        self.assertEqual(v.summary()['available'],1)
        self.assertFalse(v.detail('0',v.view_id)['admission']['formal_R1_qualified'])
        with self.assertRaises(ValueError):v.detail('2',v.view_id)
        with self.assertRaises(ValueError):v.page('stale')
        q=QualityView(self.root,scope='qualified');self.addCleanup(q.close)
        self.assertEqual(q.summary()['available'],0);self.assertEqual(q.page(q.view_id,'wheat')['items'],[])

    def test_modified_ledger_fails_closed(self):
        db=sqlite3.connect(self.root/'quality/qualification.sqlite');db.execute("UPDATE chunks SET status='qualified'");db.commit();db.close()
        with self.assertRaises(ValueError):QualityView(self.root)


if __name__=='__main__':unittest.main()
