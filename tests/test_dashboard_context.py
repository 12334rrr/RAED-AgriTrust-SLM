import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust.dashboard.context import page,archived_parent
from raed_agritrust.dashboard.data import DashboardError
from raed_agritrust.data_pipeline.contract import file_hash,text_hash
from raed_agritrust.data_pipeline.store import Store


class ContextDashboardTests(unittest.TestCase):
    def test_selected_view_denial_is_not_reported_as_integer_error(self):
        from raed_agritrust.selection_view import VERSION
        self.manifest['schema_version']=VERSION
        with patch('raed_agritrust.dashboard.context.View',side_effect=ValueError('excluded or changed')):
            with self.assertRaisesRegex(DashboardError,'选择视图'):page(self.root,'a'*64)
            with self.assertRaisesRegex(DashboardError,'选择视图'):archived_parent(self.root,'a'*64)

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.base=self.root/'data/processed/acquisition-release/fixture';self.base.mkdir(parents=True)
        with sqlite3.connect(self.base/'lookup.sqlite')as db:
            db.execute('CREATE TABLE chunks(id TEXT PRIMARY KEY,payload BLOB)');db.executemany('INSERT INTO chunks VALUES(?,?)',[(x*64,b'fixture')for x in 'ab'])
        self.db=self.root/'data/processed/context-release/fixture/contexts.sqlite';self.db.parent.mkdir(parents=True)
        self.first='农业🌱 '+('Complete sentence about crops. '*600)
        self.row=dict(chunk_ids=['a'*64,'b'*64],segments=[dict(start=0,end=len(self.first),text=self.first),dict(start=len(self.first)+20,end=len(self.first)+24,text='tail')],parent_chars=len(self.first)+24,
                      source_complete=False,source_id='fixture',source_hash='s',source_attribution={},license='fixture',license_scope='candidate',covered_chars=len(self.first)+4,scope='Indexed context only')
        with sqlite3.connect(self.db)as db:
            db.executescript('CREATE TABLE members(cid TEXT PRIMARY KEY,context_id TEXT);CREATE TABLE contexts(id TEXT PRIMARY KEY,payload BLOB)')
            db.execute('INSERT INTO contexts VALUES(?,?)',('p',Store.pack(self.row)));db.executemany('INSERT INTO members VALUES(?,?)',[(x*64,'p')for x in 'ab'])
        self.ref=dict(run_id='fixture',consumption_sha256='a'*64)
        self.manifest=dict(corpus_sha256='b'*64,lookup_sha256=file_hash(self.base/'lookup.sqlite'),index_eligible_chunks=2)
        self.mp=self.root/'data/manifests/fixture-contexts/consumption.json';self.mp.parent.mkdir(parents=True)
        self.mp.write_text(json.dumps(dict(schema_version='indexed-parent-context-release-v1',status='ready',corpus_sha256='b'*64,lookup_sha256=self.manifest['lookup_sha256'],consumption_sha256='a'*64,chunks=2,full_actual_chunk_id_coverage=True,database_path=str(self.db.relative_to(self.root)),database_sha256=file_hash(self.db))))
        self.pointer=self.root/'data/manifests/active-corpus-context.json';self.pointer.write_text(json.dumps(dict(run_id='fixture',consumption_path=str(self.mp.relative_to(self.root)),consumption_sha256=file_hash(self.mp))))
        stub=patch('raed_agritrust.dashboard.context.active_global',return_value=(self.ref,self.manifest,self.base));stub.start();self.addCleanup(stub.stop)

    def test_all_characters_are_paged_and_gap_is_visible(self):
        result=[];offset=0
        while True:
            p=page(self.root,'a'*64,offset,10000,'fixture');result.append(p['text'])
            if p['next_offset']is None:break
            offset=p['next_offset']
        text=''.join(result)
        self.assertTrue(text.startswith(self.first));self.assertTrue(text.endswith('tail'))
        self.assertIn('未入库原文区间',text)
        self.assertFalse(p['source_complete'])
        self.assertEqual(page(self.root,'a'*64,full=True)['context'],self.row)

    def test_old_version_or_modified_context_is_rejected(self):
        with self.assertRaises(DashboardError):page(self.root,'a'*64,expected_run='old')
        with self.db.open('ab')as f:f.write(b'tamper')
        with self.assertRaises(DashboardError):page(self.root,'a'*64)

    def test_not_ready_and_missing_id_are_distinct(self):
        with self.assertRaises(DashboardError):page(self.root,'f'*64)
        self.pointer.unlink();self.assertEqual(page(self.root,'a'*64)['status'],'not_ready')

    def test_archived_parent_is_complete_but_does_not_expand_index_scope(self):
        text='Entire source beginning. '+self.first+' Entire source ending.'
        parent_path=self.root/'data/quarantine/full-unification/source/state.sqlite';parent_path.parent.mkdir(parents=True)
        parent=dict(record_id='parent',doc_id='doc',source_hash='source',content=dict(title='Synthetic archive',text=text),quality={'terminal_state':'needs_review'})
        with sqlite3.connect(parent_path)as db:db.execute('CREATE TABLE records(rid TEXT PRIMARY KEY,payload BLOB)');db.execute('INSERT INTO records VALUES(?,?)',('parent',Store.pack(parent)))
        leaf=self.root/'data/manifests/leaf/consumption.json';leaf.parent.mkdir(parents=True);leaf.write_text(json.dumps(dict(source_parent_database=dict(path=str(parent_path.relative_to(self.root)),sha256=file_hash(parent_path)))))
        self.manifest['inputs']=[dict(run_id='leaf',consumption_path=str(leaf.relative_to(self.root)),consumption_sha256=file_hash(leaf))]
        chunk=dict(record_id='parent',doc_id='doc',source_hash='source',doc_version=text_hash(text),consolidation_source_run='leaf',char_start=25,char_end=50,text=text[25:50])
        with sqlite3.connect(self.base/'lookup.sqlite')as db:db.execute('UPDATE chunks SET payload=? WHERE id=?',(Store.pack(chunk),'a'*64))
        self.manifest['lookup_sha256']=file_hash(self.base/'lookup.sqlite')
        parts=[];offset=0
        while True:
            result=archived_parent(self.root,'a'*64,offset,10000,'fixture');parts.append(result['text'])
            if result['next_offset']is None:break
            offset=result['next_offset']
        self.assertEqual(''.join(parts),text)
        self.assertIn('仅供来源审查',result['scope'])
        self.assertEqual(result['parent_quality_state'],'needs_review')
        self.assertTrue(result['archive_coverage_complete'])
        self.assertEqual(result['upstream_completeness'],'not_verified')
        with self.assertRaises(DashboardError):archived_parent(self.root,'a'*64,expected_run='old')


if __name__=='__main__':unittest.main()
