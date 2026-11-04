"""A genuinely verified fixture subset can be nonzero; manifest counters cannot release it."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from raed_agritrust.knowledge_quality import verify_qualification, CRITERIA
from raed_agritrust.data_completion import binding, dump
from raed_agritrust.data_pipeline.contract import digest, text_hash
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.auto_release.index_v2 import build_sharded_index


class QualificationExportTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.out=self.root/'quality';self.out.mkdir()
        text='Agricultural machinery supports soil cultivation and seed sowing.'
        raw=self.root/'raw';raw.write_text(text)
        self.row=dict(chunk_id='c',record_id='r',doc_id='d',text=text,text_sha256=text_hash(text),doc_version=text_hash(text),source_hash=text_hash(text),upstream_locator=dict(path='raw'),char_start=0,char_end=len(text),split='train',source_family='f',language='en',source_id='s',rights_decision_ref='permission',consolidation_source_run='cohort')
        protocol=dict(schema_version='r1-quality-evidence-v1',criteria=list(CRITERIA),as_of='2026-11-04');dump(self.root/'protocol.json',protocol)
        identity=self.root/'identity';identity.write_text('TEST FIXTURE ONLY; no real project reviewer or authorization')
        ref=binding(self.root,identity)
        dump(self.root/'people.json',{'human-fixture':dict(role='data_quality_reviewer',human_review_performed=True,authorization_evidence=ref,independent_identity_ref=ref)})
        review=dict(chunk_id='c',text_sha256=text_hash(text),protocol_sha256=digest(protocol),reviewer='human-fixture',method='human_quality_review',decision='accept',reviewed_at=datetime.now(timezone.utc).isoformat(),criteria={k:dict(decision='passed',basis='Fixture substantive assessment: '+k,evidence_spans=[dict(start=0,end=len(text),surface=text)])for k in CRITERIA})
        (self.root/'reviews.jsonl').write_text(json.dumps(review)+'\n')
        parent=dict(content=dict(text=text),source_hash=text_hash(text))
        p=self.root/'parents.sqlite';db=sqlite3.connect(p);db.execute('CREATE TABLE records(rid,payload)');db.execute('INSERT INTO records VALUES(?,?)',('r',Store.pack(parent)));db.commit();db.close()
        vdb=sqlite3.connect(':memory:');self.addCleanup(vdb.close);vdb.executescript('CREATE TABLE selected(cid,pkey);CREATE TABLE metadata(pkey,payload);')
        vdb.execute("INSERT INTO selected VALUES('c','p')");vdb.execute('INSERT INTO metadata VALUES(?,?)',('p',Store.pack(dict(parent_reference=binding(self.root,p),parent_payload_sha256=digest(parent)))))
        view=SimpleNamespace(m=dict(output_id='snapshot'),db=vdb,get=lambda _:self.row,close=lambda:None)
        source=dict(source_id='s',status='approved',rights={p:('yes'if p in ('index','download')else'unknown')for p in ('index','download','train','distill','redistribute','external_teacher')},reviewer='fixture',reviewed_at='2026-11-01',permission_evidence_ref='fixture',contains_personal_data=False,valid_from='2026-01-01',valid_until='2027-01-01')
        ledger=SimpleNamespace(effective_record=lambda _:source,decisions=lambda _:dict(decision_ref='permission',purposes=dict(index=dict(eligible=True))))
        for name,value in [('active_integrity_view',lambda _:view),('ledger_for',lambda *a:(ledger,[])),('load_active',lambda _: (set(),[]))]:
            mock=patch('raed_agritrust.knowledge_quality.'+name,side_effect=value);mock.start();self.addCleanup(mock.stop)
        db=sqlite3.connect(self.out/'qualification.sqlite');db.execute('CREATE TABLE chunks(cid,status,row_sha,reasons,cohort)');db.execute('INSERT INTO chunks VALUES(?,?,?,?,?)',('c','qualified',digest(self.row),'[]','cohort'));db.commit();db.close()
        (self.out/'qualified-corpus.jsonl').write_text(json.dumps(self.row)+'\n')
        (self.out/'qualified-ids.jsonl').write_text(json.dumps(dict(chunk_id='c',source_row_sha256=digest(self.row)))+'\n')
        build_sharded_index(self.out/'qualified-corpus.jsonl',self.out/'index',corpus_sha256=binding(self.root,self.out/'qualified-corpus.jsonl')['sha256'],n_shards=2,log=lambda _:None)
        dump(self.out/'report.json',dict(counts=dict(scanned=1),formal_R1=1));self.freeze()

    def freeze(self):
        dump(self.out/'manifest.json',dict(schema_version='r1-quality-evidence-v1',inputs=[binding(self.root,self.root/p)for p in ('protocol.json','people.json','reviews.jsonl')],outputs=[binding(self.root,p)for p in self.out.rglob('*')if p.is_file()and p.name!='manifest.json'],source_snapshot='snapshot',protocol=binding(self.root,self.root/'protocol.json'),roster=binding(self.root,self.root/'people.json'),reviews=binding(self.root,self.root/'reviews.jsonl'),report=binding(self.root,self.out/'report.json')))

    def test_nonzero_fixture_subset_replayed_from_review_original_and_index(self):
        r=verify_qualification(self.root,self.out/'manifest.json')
        self.assertEqual(r['qualified'],1);self.assertEqual(r['actual_index_members'],1)
        self.assertEqual(r['status'],'in_progress');self.assertEqual(r['target'],1000000)

    def test_edited_counter_or_missing_id_cannot_release(self):
        dump(self.out/'report.json',dict(counts=dict(scanned=1),formal_R1=1000000));self.freeze()
        with self.assertRaisesRegex(ValueError,'database/report'):verify_qualification(self.root,self.out/'manifest.json')
        dump(self.out/'report.json',dict(counts=dict(scanned=1),formal_R1=1))
        (self.out/'qualified-ids.jsonl').write_text('');self.freeze()
        with self.assertRaises((ValueError,TypeError)):verify_qualification(self.root,self.out/'manifest.json')

    def test_actual_index_change_cannot_be_hidden_by_rebinding_outer_manifest(self):
        for path in (self.out/'index').glob('*.sqlite'):
            db=sqlite3.connect(path);db.execute("DELETE FROM docs WHERE chunk_id='c'");db.commit();db.close()
        self.freeze()
        with self.assertRaises(ValueError):verify_qualification(self.root,self.out/'manifest.json')


if __name__=='__main__':unittest.main()
