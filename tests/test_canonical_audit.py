import json
from pathlib import Path
import tempfile
import unittest
import sqlite3

from raed_agritrust.auto_release.canonical_audit import SelectionGraph,audit,restore_provenance
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.auto_release.consolidated import release
from raed_agritrust.data_pipeline.contract import file_hash,text_hash


class CanonicalAuditTests(unittest.TestCase):
    def test_original_provenance_and_quality_fields_cannot_change_with_rebound_corpus(self):
        for field,value in [('source_hash','b'*64),('upstream_locator',{'path':'data/raw/wrong.xml'}),
                            ('quality_decision_ref','changed'),('license_scope','changed')]:
            with self.subTest(field=field),tempfile.TemporaryDirectory()as directory:
                root=Path(directory);cfg=self.make_release(root);run='fixture-canonical-index'
                p=root/'data/processed/acquisition-release'/run/'knowledge_corpus.jsonl'
                row=json.loads(p.read_text());row[field]=value;p.write_text(json.dumps(row)+'\n')
                mpath=root/'data/manifests'/run/'consumption.json';m=json.loads(mpath.read_text())
                m['corpus_sha256']=file_hash(p);mpath.write_text(json.dumps(m))
                with self.assertRaisesRegex(ValueError,'output text, identity, provenance, purpose or span changed'):
                    audit(root,cfg,run)

    def test_legacy_repair_binds_exact_parent_span_and_frozen_split(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory).resolve();raw=root/'data/raw/fixture.xml';raw.parent.mkdir(parents=True);raw.write_text('Synthetic original')
            row=self.row('fixture','Wheat soil','family');row.pop('source_hash');row.pop('upstream_locator')
            parent={**row,'content':{'text':row['text']},'source_hash':file_hash(raw),'upstream_locator':{'path':'data/raw/fixture.xml'}}
            with sqlite3.connect(':memory:')as db:
                db.executescript('CREATE TABLE records(rid TEXT,payload BLOB);CREATE TABLE split_groups(family TEXT,group_id TEXT,split TEXT);')
                db.execute('INSERT INTO records VALUES(?,?)',(row['record_id'],Store.pack(parent)))
                db.execute('INSERT INTO split_groups VALUES(?,?,?)',('family','family','train'))
                repaired=restore_provenance(row,db,root,{})
                self.assertEqual(repaired['source_hash'],file_hash(raw))
                with self.assertRaisesRegex(ValueError,'legacy frozen parent split changed'):
                    restore_provenance({**row,'split':'test'},db,root,{})

    def row(self,cid,text,family,split='train'):
        return dict(chunk_id=cid,doc_id=cid,record_id=cid,source_id='fixture',source_hash='a'*64,
                    source_family=family,split_group_id=family,upstream_locator={'path':'data/raw/fixture.xml'},
                    char_start=0,char_end=len(text),text=text,text_sha256=text_hash(text),split=split,
                    license='CC0-1.0',source_attribution={'title':'Synthetic test fixture'})

    def test_independent_graph_propagates_conflicts_and_preserves_sensitive_text(self):
        graph=SelectionGraph()
        rows=[self.row('a','Wheat\nsoil','a'),self.row('b','Wheat soil','b','test'),
              self.row('c','Other parent statement','a'),self.row('d','40 mg wheat','d'),self.row('e','4 mg wheat','e')]
        for row in rows:graph.add(row,'fixture')
        self.assertEqual({r[1]for r in graph.expected().values()},{'d','e'})
        with self.assertRaisesRegex(ValueError,'different original text'):
            graph.add(self.row('d','40 mg\nwheat','d'),'fixture')

    def make_release(self,root):
        upstream='fixture-upstream-index';corpus=root/'data/processed/acquisition-release'/upstream/'knowledge_corpus.jsonl'
        corpus.parent.mkdir(parents=True)
        rows=[self.row('a','Wheat\nsoil','a'),self.row('b','Wheat soil','b','test'),
              self.row('c','Other parent statement','a'),self.row('d','Independent root evidence','d')]
        corpus.write_text(''.join(json.dumps(row)+'\n'for row in rows))
        m=root/'data/manifests'/upstream/'consumption.json';m.parent.mkdir(parents=True)
        m.write_text(json.dumps(dict(schema_version='acquisition-index-release-v2',output_id=upstream,
                                   indexed_id_coverage=1.0,corpus_sha256=file_hash(corpus))))
        cfg=root/'configs/test.json';cfg.parent.mkdir();cfg.write_text(json.dumps(dict(
            schema_version='consolidated-index-config-v1',dedup_text_key='nfc-all-whitespace-v2',
            conflict_closure='whole-frozen-family-v2',reserve_bytes=0,index_shards=2,
            inputs=[dict(run_id=upstream,path=str(corpus.relative_to(root)),sha256=file_hash(corpus),
                         consumption_path=str(m.relative_to(root)),consumption_sha256=file_hash(m))])))
        release(root,cfg,'fixture-canonical-index')
        return cfg

    def test_full_real_fixture_index_and_tamper_rejection(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);cfg=self.make_release(root)
            result=audit(root,cfg,'fixture-canonical-index')
            self.assertEqual(result['index_eligible_chunks'],1)
            self.assertEqual(result['index_quarantined_unique_texts'],2)
            self.assertTrue(result['actual_index_and_lookup_ids_equal_expected'])
            self.assertEqual(result['formal_R1'],0)
            p=root/'data/processed/acquisition-release/fixture-canonical-index/knowledge_corpus.jsonl'
            p.write_text(p.read_text()+'\n')
            with self.assertRaisesRegex(ValueError,'output corpus or lookup changed'):
                audit(root,cfg,'fixture-canonical-index')
