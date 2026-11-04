"""Consume a real miniature disk index and reject altered or unbound exports."""
import json
from pathlib import Path
import tempfile
import shutil
from copy import deepcopy
import unittest
from raed_agritrust.source_bound_training import sample,VERSION
from raed_agritrust.training_data import TrainingData
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.data_pipeline.contract import row_hash
from raed_agritrust.auto_release.index_v2 import build_sharded_index


class TrainingConsumerTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.out=self.root/'release';self.out.mkdir()
        text='The rhizosphere is a zone of biological activity surrounding plant roots.'
        row=dict(chunk_id='old',record_id='r',doc_id='d',doc_version='v',source_hash='h',source_id='s',source_family='f',split='train',language='en',license='CC-BY-4.0',char_start=0,text=text,upstream_locator=dict(path='raw'),source_attribution=dict(title='Fixture wheat source',authors=['Fixture'],source_url='https://example.org/fixture',license_url='https://creativecommons.org/licenses/by/4.0/'))
        permission=dict(decision_ref='fixture-only',purposes={p:dict(eligible=True)for p in ('index','train')})
        c,q,msg=sample(row,dict(subject='The rhizosphere',start=0,end=len(text)),dict(min_definition_chars=40,max_definition_chars=400,support_scope='Fixture source claim'),permission)
        for name,r in [('knowledge.jsonl',c),('evidence-qa-train.jsonl',q),('messages-train.jsonl',msg)]:
            (self.out/name).write_text(json.dumps(r)+'\n')
        build_sharded_index(self.out/'knowledge.jsonl',self.out/'index',corpus_sha256=binding(self.root,self.out/'knowledge.jsonl')['sha256'],n_shards=2,log=lambda _:None)
        dump(self.out/'report.json',dict(accepted_knowledge=1,evidence_qa_train=1,messages_train=1))
        self.freeze()

    def freeze(self):
        dump(self.out/'manifest.json',dict(schema_version=VERSION,outputs=[binding(self.root,p)for p in self.out.rglob('*')if p.is_file()and p!=self.out/'manifest.json']))
        self.ref=binding(self.root,self.out/'manifest.json')

    def test_actual_batches_search_and_source_detail(self):
        v=TrainingData(self.root,self.ref);self.addCleanup(v.close)
        self.assertEqual([len(b)for b in v.batches()], [1]);page=v.page(v.view,'rhizosphere')
        self.assertEqual(page['total'],1);self.assertEqual(v.detail(page['items'][0]['sample_id'],v.view)['knowledge']['text'],v.knowledge[next(iter(v.knowledge))]['text'])
        with self.assertRaises(ValueError):v.export('messages_train','stale')
        with self.assertRaises(ValueError):v.export('../raw',v.view)

    def test_altered_export_is_not_loaded(self):
        with(self.out/'messages-train.jsonl').open('a')as f:f.write('{}\n')
        with self.assertRaises(ValueError):TrainingData(self.root,self.ref)

    def test_rebound_bad_message_roles_and_fabricated_count_are_rejected(self):
        path=self.out/'messages-train.jsonl';r=json.loads(path.read_text());r['messages'][1]['role']='assistant';r['row_sha256']=row_hash(r);path.write_text(json.dumps(r)+'\n');self.freeze()
        with self.assertRaisesRegex(ValueError,'messages'):TrainingData(self.root,self.ref)
        r['messages'][1]['role']='user';r['row_sha256']=row_hash(r);path.write_text(json.dumps(r)+'\n')
        dump(self.out/'report.json',dict(accepted_knowledge=1000000,evidence_qa_train=1,messages_train=1));self.freeze()
        with self.assertRaisesRegex(ValueError,'actual rows'):TrainingData(self.root,self.ref)

    def test_copied_manifest_cannot_authorize_an_unbound_role(self):
        other=self.root/'other';other.mkdir();(other/'manifest.json').write_bytes((self.out/'manifest.json').read_bytes());(other/'report.json').write_bytes((self.out/'report.json').read_bytes())
        with self.assertRaisesRegex(ValueError,'unbound'):TrainingData(self.root,binding(self.root,other/'manifest.json'))

    def test_search_paginates_all_matches_beyond_the_retriever_cap(self):
        knowledge=json.loads((self.out/'knowledge.jsonl').read_text());qa=json.loads((self.out/'evidence-qa-train.jsonl').read_text());message=json.loads((self.out/'messages-train.jsonl').read_text())
        cs=[];qs=[];ms=[]
        for i in range(80):
            c,q,m=deepcopy(knowledge),deepcopy(qa),deepcopy(message)
            c['chunk_id']=str(i);q['citation']['chunk_id']=str(i);q['sample_id']=str(i);q['row_sha256']=row_hash(q)
            m['sample_id']=str(i);m['evidence_sample_id']=str(i);m['row_sha256']=row_hash(m)
            cs.append(c);qs.append(q);ms.append(m)
        for name,rows in [('knowledge.jsonl',cs),('evidence-qa-train.jsonl',qs),('messages-train.jsonl',ms)]:
            (self.out/name).write_text(''.join(json.dumps(r)+'\n'for r in rows))
        shutil.rmtree(self.out/'index')
        build_sharded_index(self.out/'knowledge.jsonl',self.out/'index',corpus_sha256=binding(self.root,self.out/'knowledge.jsonl')['sha256'],n_shards=1,log=lambda _:None)
        dump(self.out/'report.json',dict(accepted_knowledge=80,evidence_qa_train=80,messages_train=80));self.freeze()
        v=TrainingData(self.root,self.ref);self.addCleanup(v.close)
        found=[];after=0
        while True:
            page=v.page(v.view,'rhizosphere',after=after,limit=20);self.assertEqual(page['total'],80);found.extend(r['sample_id']for r in page['items'])
            if page['next_cursor']is None:break
            after=page['next_cursor']
        self.assertEqual(len(found),80);self.assertEqual(len(set(found)),80)


if __name__=='__main__':unittest.main()
