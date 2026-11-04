"""Subtraction is versioned; retained source text and attribution cannot drift."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust import paragraph_cpt as base
from raed_agritrust import paragraph_cpt_refinement as refine
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.data_pipeline.contract import text_hash,row_hash
from raed_agritrust.data_pipeline.store import Store


class ParagraphRefinementTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name).resolve();self.source=self.root/'primary';self.source.mkdir()
        producer=self.root/'refinement.py';shutil.copyfile(refine.__file__,producer);self.patchfile=patch.object(refine,'__file__',str(producer));self.patchfile.start();self.addCleanup(self.patchfile.stop)
        actual=Path(base.__file__).resolve().parents[2]/'configs/data/pmc-paragraph-scope-20261104-02.json';self.cfg=json.loads(actual.read_text());self.config=self.root/'config.json';dump(self.config,self.cfg)
        self.scfg=self.root/'source-config.json';dump(self.scfg,dict(index_shards=2));self.rows=[];db=base.open_state(self.source/'corpus.sqlite')
        for i,text in enumerate(['Wheat roots were measured under the specific soil conditions reported in this study.','This work was funded by the fixture research programme and its declared research grant.','Maize growth was measured in another field under the reported experimental conditions.']):
            attr=dict(title='Fixture crop study',authors=['Fixture Author'],license_url='https://creativecommons.org/licenses/by/4.0/',source_url='https://example.org/fixture')
            row=dict(chunk_id=str(i),text=text,text_sha256=text_hash(text),split='train',source_family='family',source_hash='source-hash',source_key='key',rights_decision_id='decision',source_attribution=attr,char_start=i*100,char_end=i*100+len(text),quality=dict(status='accepted_auto',human_review_performed=False,expert_verified=False,teacher_distillation=False,formal_R1_qualified=False))
            self.rows.append(row);db.execute('INSERT INTO rows(cid,pkey,source_key,payload)VALUES(?,?,?,?)',(str(i),'p','key',Store.pack(row)))
        self.right=dict(source_key='key',decision_id='decision',purposes=dict(index='yes',train='yes'),basis=dict(article_sha256='source-hash'))
        self.decision=dict(pkey='p',cohort='fixture',selected_children=[dict(chunk_id='original-child')],paragraphs=[dict(chunk_id=str(i),status='accepted_auto',reasons=[])for i in range(3)])
        db.execute('INSERT INTO rights VALUES(?,?)',('key',Store.pack(self.right)));db.execute('INSERT INTO decisions VALUES(?,?,?)',('p','fixture',Store.pack(self.decision)));db.commit()
        base.export_files(self.root,self.source,db,dict(index_shards=2));db.close()
        dump(self.source/'report.json',dict(knowledge=3,cpt_train=3,documents=1,parents_processed=1,source_entries=1,reasons={},human_review_performed=False,formal_R1_R4_completion=False,teacher_distillation=0,expert_verified=0))
        self.manifest=self.source/'manifest.json';dump(self.manifest,dict(schema_version=base.VERSION,config=binding(self.root,self.scfg),inputs=[binding(self.root,self.scfg)],outputs=[binding(self.root,p)for p in self.source.rglob('*')if p.is_file()]))
        self.real_source_audit=refine.source_audit
        self.proof=patch.object(refine,'source_audit',return_value=(dict(status='ready',knowledge=3),[]));self.proof.start();self.addCleanup(self.proof.stop)
        owner=self
        class FixtureInputs:
            def __init__(self,*args):pass
            def materialize(self,*args):return deepcopy(owner.rows),deepcopy(owner.decision),deepcopy(owner.right)
            def close(self):pass
        self.inputs=patch.object(base,'Inputs',FixtureInputs);self.inputs.start();self.addCleanup(self.inputs.stop)

    def build(self):return refine.build(self.root,self.manifest,self.config,'refined-fixture-01')

    def test_actual_subset_exports_index_and_primary_replay(self):
        p=self.build();r=refine.verify_release(self.root,p)
        self.assertEqual((r['knowledge'],r['declarations_quarantined']),(2,1))
        rows=[json.loads(x)for x in (p.parent/'records.jsonl').read_text().splitlines()]
        self.assertEqual(rows,[self.rows[0],self.rows[2]])
        self.assertEqual(json.loads((self.source/'records.jsonl').read_text().splitlines()[1])['text'],self.rows[1]['text'])
        with self.assertRaisesRegex(ValueError,'immutable'):self.build()

    def test_rehashed_modified_training_text_still_fails_original_subset(self):
        p=self.build();f=p.parent/'cpt-train.jsonl';rows=[json.loads(x)for x in f.read_text().splitlines()];rows[0]['text']='Invented answer.';rows[0]['row_sha256']=row_hash(rows[0]);f.write_text(''.join(json.dumps(r)+'\n'for r in rows))
        m=json.loads(p.read_text());m['outputs']=[binding(self.root,f)if r['path']==str(f.relative_to(self.root))else r for r in m['outputs']];dump(p,m)
        with self.assertRaisesRegex(ValueError,'original subset'):refine.verify_release(self.root,p)

    def test_cached_source_audit_cannot_bind_other_release_or_changed_log(self):
        log=self.root/'audit.log';log.write_text('{"status":"ready"}\n');producer=self.root/'producer.py';producer.write_text('# fixture only\n')
        proof=dict(schema_version='paragraph-source-verification-receipt-v1',source_manifest=dict(path='foreign'),process_exit_code=0,verification_log=binding(self.root,log),producer=binding(self.root,producer),result=dict(status='ready'))
        receipt=self.root/'receipt.json';dump(receipt,proof);cfg=dict(self.cfg,source_verification=binding(self.root,receipt));source_ref=binding(self.root,self.manifest);sm=json.loads(self.manifest.read_text())
        with self.assertRaisesRegex(ValueError,'does not bind'):self.real_source_audit(self.root,source_ref,sm,cfg)
        proof['source_manifest']=source_ref;dump(receipt,proof);cfg['source_verification']=binding(self.root,receipt);log.write_text('{"status":"ready","fabricated":true}\n')
        with self.assertRaisesRegex(ValueError,'frozen evidence changed'):self.real_source_audit(self.root,source_ref,sm,cfg)

    def test_revised_decision_preserves_original_and_other_paragraphs(self):
        old=deepcopy(self.decision);new=refine.decision_after(old,{'1':dict(reasons=['publication_funding_declaration'])})
        self.assertEqual(old,self.decision);self.assertEqual(new['paragraphs'][0],old['paragraphs'][0]);self.assertEqual(new['paragraphs'][1]['status'],'quarantine')
        self.assertEqual(refine.findings('The authors report that maize grew under drought conditions.',self.cfg),[])
        self.assertIn('publication_administrative_declaration',refine.findings('The authors declare no competing financial interests.',self.cfg))
        self.assertIn('publication_authorship_or_acknowledgment',refine.findings('All authors listed made a substantial contribution.',self.cfg))
        self.assertIn('publication_administrative_declaration',refine.findings('The authors declare that data are available on request.',self.cfg))
        self.assertEqual(refine.findings('Agricultural field data.',self.cfg,'Millet manuring in Neolithic agriculture'),[])
        self.assertIn('industrial_or_geotechnical_topic',refine.findings('Rice husk fibres.',self.cfg,'Rice husk concrete wallboards'))
