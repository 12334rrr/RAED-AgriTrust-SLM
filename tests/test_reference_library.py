"""Purpose gates and real materialized reading/search failure cases."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from raed_agritrust.reference_library import assess, effective_parent, Library, VERSION, rights_check
from raed_agritrust.data_completion import binding, dump
from raed_agritrust.data_pipeline.contract import text_hash
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.auto_release.index_v2 import build_sharded_index


class ReferenceEligibilityTest(unittest.TestCase):
    def setUp(self):
        self.cfg=dict(as_of='2026-11-04',min_chars=10,max_chars=4000,encyclopedia_titles=['农学'],research_title_pattern=r'\bwheat\b')
        self.source=dict(source_id='test-wheat',status='approved',rights={p:('yes'if p in ('download','index')else'unknown')for p in ('download','index','train','distill','redistribute','external_teacher')},reviewer='automatic-test-fixture',reviewed_at='2026-11-01',permission_evidence_ref='fixture-only',contains_personal_data=False,review_mode='auto_verified',valid_from='2026-11-01',valid_until='2027-01-01')
        text='Wheat seed response was observed in this laboratory study.'
        self.parent=dict(record_id='r',doc_id='d',source_hash='h',content=dict(text=text),record_type='document',metadata=dict(evidence_class='research_fulltext',benchmark_or_eval_origin=False,benchmark_group=False),split='train',rights=dict(decision_ref='permission',purposes={p:dict(eligible=True)for p in ('download','index')}))
        self.row=dict(record_id='r',doc_id='d',source_hash='h',doc_version=text_hash(text),char_start=0,char_end=len(text),text=text,text_sha256=text_hash(text),rights_decision_ref='permission',split='train',source_family='family',language='en',source_id='test-wheat',license='CC-BY-4.0',source_attribution=dict(title='Wheat seed response',authors=['Fixture'],source_url='https://example.org/article',license_url='https://creativecommons.org/licenses/by/4.0/',changes='fixture extraction'))

    def test_nonexpert_reading_does_not_grant_other_purposes(self):
        self.assertEqual(assess(self.row,self.parent,self.source,self.cfg,set()),[])
        self.assertEqual(self.source['rights']['train'],'unknown')

    def test_unknown_rights_and_expired_evidence_block(self):
        self.source['rights']['index']='unknown'
        self.assertIn('index:rights_not_yes',assess(self.row,self.parent,self.source,self.cfg,set()))
        self.source['valid_until']='2026-01-01'
        self.assertIn('rights_date_outside_validity',rights_check(self.source,self.cfg['as_of']))

    def test_changed_span_is_hard_failure(self):
        self.row['text']=self.row['text'].replace('seed','crop')
        with self.assertRaisesRegex(ValueError,'span'):assess(self.row,self.parent,self.source,self.cfg,set())

    def test_heldout_and_unknown_origin_stay_excluded(self):
        self.assertIn('held_out_family_or_split',assess(self.row,self.parent,self.source,self.cfg,{'family'}))
        self.row['split']='test'
        self.assertIn('held_out_family_or_split',assess(self.row,self.parent,self.source,self.cfg,set()))
        self.parent['metadata']['benchmark_or_eval_origin']=None
        self.assertIn('evaluation_or_unknown_origin',assess(self.row,self.parent,self.source,self.cfg,set()))

    def test_source_wide_risk_not_hidden_by_safe_child(self):
        self.parent['content']['text']+=' A pesticide application is discussed.'
        self.row['doc_version']=text_hash(self.parent['content']['text'])
        self.assertIn('high_risk_source',assess(self.row,self.parent,self.source,self.cfg,set()))

    def test_final_parent_and_new_rights_sidecars_are_replayed(self):
        raw=deepcopy(self.parent);raw['split']='unassigned';raw['metadata'].pop('benchmark_group');raw['source_family']='family';raw['content']['correct_options']=[];raw['dedup']=dict(exact_group='exact')
        raw['rights']['decision_ref']='old-unreviewed';raw['rights']['purposes']['index']['eligible']=False
        db=sqlite3.connect(':memory:');db.executescript("CREATE TABLE split_groups(family,group_id,split,benchmark);INSERT INTO split_groups VALUES('family','group','train',0);CREATE TABLE exact_groups(key,representative);INSERT INTO exact_groups VALUES('exact','r');")
        try:
            final=effective_parent(raw,db)
            self.assertEqual(raw['split'],'unassigned');self.assertEqual(final['split'],'train')
            self.assertEqual(assess(self.row,final,self.source,self.cfg,set(),self.parent['rights']),[])
            wrong=deepcopy(self.parent['rights']);wrong['decision_ref']='other'
            self.assertIn('original_purpose_proof_missing',assess(self.row,final,self.source,self.cfg,set(),wrong))
            db.execute("UPDATE split_groups SET split='test'")
            self.assertIn('held_out_family_or_split',assess(self.row,effective_parent(raw,db),self.source,self.cfg,set(),self.parent['rights']))
        finally:db.close()


class ReferenceReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.base=self.root/'release';self.base.mkdir()
        db=sqlite3.connect(self.base/'library.sqlite');db.executescript('CREATE TABLE rows(ordinal INTEGER PRIMARY KEY,cid TEXT,pkey TEXT,language TEXT,title TEXT,payload BLOB);CREATE TABLE contexts(pkey TEXT,payload BLOB);')
        rows=[]
        for n in range(301):
            row=dict(chunk_id=f'{n:064x}',doc_id=str(n),split='train',source_id='fixture',language='zh'if n==300 else'en',text=f'wheat reference {n}.',local_reference=dict(formal_R1_qualified=False))
            rows.append(row);db.execute('INSERT INTO rows VALUES(?,?,?,?,?,?)',(n+1,row['chunk_id'],str(n),row['language'],'fixture',Store.pack(row)));db.execute('INSERT INTO contexts VALUES(?,?)',(str(n),Store.pack(dict(segments=[dict(start=0,end=len(row['text']),text=row['text'])]))))
        db.commit();db.close()
        with (self.base/'records.jsonl').open('w')as f:
            for row in rows:f.write(json.dumps(row)+'\n')
        corpus_ref=binding(self.root,self.base/'records.jsonl')
        build_sharded_index(self.base/'records.jsonl',self.base/'index',corpus_sha256=corpus_ref['sha256'],n_shards=4,log=lambda _:None)
        dump(self.base/'report.json',dict(records=len(rows),formal_R1=0))
        dump(self.base/'manifest.json',dict(schema_version=VERSION,accepted_purpose='local_reference_reading_and_retrieval',formal_R1_granted=False,outputs=[binding(self.root,p)for p in sorted(self.base.rglob('*'))if p.is_file()]))
        self.ref=binding(self.root,self.base/'manifest.json')

    def test_search_has_full_pagination_and_language_scope(self):
        lib=Library(self.root,self.ref)
        try:
            d=lib.page('wheat');self.assertEqual(d['total'],301);self.assertEqual(len(d['items']),10);self.assertEqual(d['next_cursor'],10)
            self.assertEqual(lib.page('wheat',after=300)['items'][0]['record']['text'].startswith('wheat'),True)
            zh=lib.page('wheat',language='zh');self.assertEqual(zh['total'],1);self.assertEqual(zh['items'][0]['record']['language'],'zh')
            self.assertFalse(lib.detail(f'{300:064x}',lib.view)['record']['local_reference']['formal_R1_qualified'])
        finally:lib.close()

    def test_stale_versions_and_foreign_ids_fail(self):
        lib=Library(self.root,self.ref)
        try:
            with self.assertRaises(ValueError):lib.detail(f'{300:064x}','')
            with self.assertRaises(ValueError):lib.detail(f'{999:064x}',lib.view)
        finally:lib.close()

    def test_changed_export_refuses_loading(self):
        with (self.base/'records.jsonl').open('a')as f:f.write('{}\n')
        with self.assertRaises(ValueError):Library(self.root,self.ref)

    def test_missing_index_dependency_refuses_loading(self):
        next((self.base/'index').glob('*.sqlite')).unlink()
        with self.assertRaises(OSError):Library(self.root,self.ref)
