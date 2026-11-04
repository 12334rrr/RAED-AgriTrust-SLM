"""Real disk-index/JSONL streaming tests; fixtures are not qualified data."""
import json
from pathlib import Path
import tempfile
import unittest

from raed_agritrust.paragraph_cpt import VERSION,open_state
from raed_agritrust.paragraph_data import ParagraphData
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.data_pipeline.contract import text_hash,row_hash
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.auto_release.index_v2 import build_sharded_index


class ParagraphConsumerTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name).resolve();self.out=self.root/'release';self.out.mkdir();db=open_state(self.out/'corpus.sqlite')
        text='Wheat growth was measured under the particular soil conditions of this agricultural study.'
        attr=dict(title='Fixture wheat study',authors=['Fixture Researcher'],source_url='https://example.org/fixture',license_url='https://creativecommons.org/licenses/by/4.0/')
        with(self.out/'records.jsonl').open('w')as corpus,(self.out/'cpt-train.jsonl').open('w')as train:
            for i in range(81):
                cid=str(i);r=dict(chunk_id=cid,text=text,text_sha256=text_hash(text),split='train',source_family='fixture-family',source_hash='fixture-source',source_key='fixture-key',rights_decision_id='fixture-decision',source_attribution=attr,char_start=i*100,char_end=i*100+len(text),quality=dict(status='accepted_auto',human_review_performed=False,expert_verified=False,teacher_distillation=False,formal_R1_qualified=False))
                db.execute('INSERT INTO rows(cid,pkey,source_key,payload) VALUES(?,?,?,?)',(cid,'parent','fixture-key',Store.pack(r)));corpus.write(json.dumps(r)+'\n')
                sample=dict(sample_id=cid,text=text,split='train',source_family='fixture-family',source_attribution=attr,rights_decision_id='fixture-decision',teacher_distillation=False,human_review_performed=False);sample['row_sha256']=row_hash(sample);train.write(json.dumps(sample)+'\n')
        right=dict(decision_id='fixture-decision',purposes=dict(index='yes',train='yes'),basis=dict(article_sha256='fixture-source'))
        db.execute('INSERT INTO rights VALUES(?,?)',('fixture-key',Store.pack(right)));db.commit();db.close()
        build_sharded_index(self.out/'records.jsonl',self.out/'index',corpus_sha256=binding(self.root,self.out/'records.jsonl')['sha256'],n_shards=1,log=lambda _:None)
        dump(self.out/'report.json',dict(knowledge=81,cpt_train=81,human_review_performed=False,formal_R1_R4_completion=False,expert_verified=0,teacher_distillation=0));self.freeze()

    def freeze(self):
        p=self.out/'manifest.json';dump(p,dict(schema_version=VERSION,formal_R1_granted=False,outputs=[binding(self.root,f)for f in self.out.rglob('*')if f.is_file()and f!=p]));self.ref=binding(self.root,p)

    def view(self):
        v=ParagraphData(self.root,self.ref);self.addCleanup(v.close);return v

    def test_every_record_streams_in_bounded_batches_and_search_has_no_64_cap(self):
        v=self.view();self.assertEqual([len(b)for b in v.batches(16)],[16,16,16,16,16,1]);ids=[]
        for offset in (0,20,40,60,80):
            p=v.page(v.view,'wheat',offset,20);self.assertEqual(p['total'],81);ids.extend(r['chunk_id']for r in p['items'])
        self.assertEqual(len(set(ids)),81)
        d=v.detail('0',v.view);self.assertEqual(len(d['context']['segments']),81)

    def test_stale_views_and_path_roles_never_export(self):
        v=self.view()
        with self.assertRaisesRegex(ValueError,'version changed'):v.page('stale')
        with self.assertRaisesRegex(ValueError,'unknown'):v.export('../raw',v.view)

    def test_rehashing_changed_training_answer_still_disagrees_with_corpus(self):
        f=self.out/'cpt-train.jsonl';rows=[json.loads(line)for line in f.read_text().splitlines()];rows[0]['text']='Invented unrelated claim.';rows[0]['row_sha256']=row_hash(rows[0]);f.write_text(''.join(json.dumps(r)+'\n'for r in rows));self.freeze();v=self.view()
        with self.assertRaisesRegex(ValueError,'differs'):list(v.batches())

    def test_unknown_training_rights_block_actual_consumption(self):
        db=__import__('sqlite3').connect(self.out/'corpus.sqlite');r=Store.unpack(db.execute('SELECT payload FROM rights').fetchone()[0]);r['purposes']['train']='unknown';db.execute('UPDATE rights SET payload=?',(Store.pack(r),));db.commit();db.close();self.freeze();v=self.view()
        with self.assertRaisesRegex(ValueError,'purpose'):list(v.batches())

    def test_fabricated_acceptance_or_counts_fail(self):
        report=self.out/'report.json';r=json.loads(report.read_text());r['expert_verified']=81;dump(report,r);self.freeze()
        with self.assertRaisesRegex(ValueError,'review claim'):self.view()
        r['expert_verified']=0;r['knowledge']=1000000;dump(report,r);self.freeze()
        with self.assertRaisesRegex(ValueError,'count'):self.view()

    def test_extra_index_file_or_modified_export_is_detected(self):
        (self.out/'index/extra.sqlite').write_bytes(b'unbound')
        with self.assertRaisesRegex(ValueError,'unbound'):self.view()
        (self.out/'index/extra.sqlite').unlink();(self.out/'cpt-train.jsonl').write_text('{}\n')
        with self.assertRaises(ValueError):self.view()


if __name__=='__main__':unittest.main()
