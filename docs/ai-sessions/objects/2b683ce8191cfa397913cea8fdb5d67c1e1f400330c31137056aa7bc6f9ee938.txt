"""Synthetic format, semantic preservation and frozen baseline regressions."""
import bz2
from copy import deepcopy
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust.data_pipeline.mediawiki import pages,content,sql_rows,agricultural_pages
from raed_agritrust.data_pipeline.jats import read,content as jats_content
from raed_agritrust.data_pipeline.contract import file_hash,digest
from raed_agritrust.data_pipeline.cross_snapshot import reconcile,constrain_splits,external_exact
from raed_agritrust.data_pipeline.store import Store

ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'configs/data-full-unification.json').read_text())


class FormatTests(unittest.TestCase):
    def test_single_surname_character_and_agricultural_institution_are_not_field_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'scope.xml.bz2'
            rows=[]
            for i,title in enumerate(('农某','合成农业大学'),1):
                rows.append(f'<page><title>{title}</title><ns>0</ns><id>{i}</id><revision><id>{i+10}</id><text>农业与土壤是人物教育经历中的一次背景提及，不是农技正文。</text></revision></page>')
            path.write_bytes(bz2.compress(('<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">'+''.join(rows)+'</mediawiki>').encode()))
            counts={}
            self.assertEqual(list(agricultural_pages(path,CFG,'zh',counts)),[])
            self.assertEqual(counts['background_entity_or_institution_excluded'],1)

    def test_typed_inventory_keeps_asset_counts_separate_from_wiki_selection(self):
        from raed_agritrust.data_pipeline.inventory import inventory
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'data/raw/a.xml.bz2';p.parent.mkdir(parents=True)
            p.write_bytes(bz2.compress(b'<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/"><page><title>Wheat</title><ns>0</ns><id>1</id><revision><id>2</id><text>Wheat crop cultivation and wheat irrigation use soil measurements.</text></revision></page></mediawiki>'))
            cfg=deepcopy(CFG)
            cfg['inputs'].update(selected_paths=['data/raw/a.xml.bz2'],source_ledgers=[],provenance_logs=[],
                typed_inputs=[dict(path='data/raw/a.xml.bz2',adapter='wikimedia_xml',dataset='wiki',language='en',revision='test')])
            with patch('raed_agritrust.data_pipeline.inventory.code_state',return_value={}):
                result=inventory(root,cfg,root/'manifest.json')
            self.assertEqual(result['asset_roles']['primary'],1)
            self.assertEqual(result['files'][0]['selection_counts']['scanned_pages'],1)
            self.assertEqual(result['files'][0]['parsed_records'],1)

    def test_namespaced_current_full_wikitext_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.xml.bz2'
            text='小麦栽培不可遗漏条件。\n{|\n! 剂量 !! 单位\n|-\n| -1.5 || m²\n|}\n{{条件|不得使用}}\n&lt;ref&gt;来源&lt;/ref&gt;'
            p.write_bytes(bz2.compress(('<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/"><page><title>小麦栽培</title><ns>0</ns><id>7</id><revision><id>9</id><timestamp>2026-10-24T00:00:00Z</timestamp><text>'+text+'</text></revision></page></mediawiki>').encode()))
            r=list(pages(p))[0]
            self.assertEqual(r['revision_id'],'9')
            c,m,kind,original=content(r,language='zh')
            for part in ('-1.5','m²','不得使用','{|'):
                self.assertIn(part,c['text'])
            self.assertFalse(m['rendered_plaintext'])
            self.assertEqual(original[r['references'][0]['char_start']:r['references'][0]['char_end']],'<ref>来源</ref>')
            counts={}
            self.assertEqual(len(list(agricultural_pages(p,CFG,'zh',counts))),1)
            self.assertEqual(counts['scanned_pages'],1)

    def test_unknown_namespace_and_zero_pages_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.xml'
            for body in ('<mediawiki/>','<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/"/>'):
                p.write_text(body)
                with self.assertRaises(ValueError):
                    list(pages(p))

    def test_extended_multiline_sql_escaping_and_explicit_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cl.sql.gz'
            body="CREATE TABLE `categorylinks` (\n `cl_from` int,\n `cl_target_id` int,\n `cl_sortkey` text\n);\nINSERT INTO `categorylinks` VALUES (1,8,'a,b'),(2,9,'it\\'s'),\n(3,10,'小麦\\n栽培');\nINSERT INTO `categorylinks` (`cl_sortkey`,`cl_from`,`cl_target_id`) VALUES ('x',4,11);\n"
            with gzip.open(p,'wt') as f:f.write(body)
            rows=list(sql_rows(p,'categorylinks'))
            self.assertEqual(len(rows),4)
            self.assertEqual(rows[1]['cl_sortkey'],"it's")
            self.assertEqual(rows[2]['cl_sortkey'],'小麦\n栽培')
            self.assertEqual(rows[3]['cl_target_id'],'11')
            with gzip.open(p,'wt') as f:f.write('INSERT INTO `categorylinks` VALUES (1,2);')
            with self.assertRaises(ValueError):list(sql_rows(p,'categorylinks'))

    def test_jats_full_body_table_and_footnote(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.xml'
            p.write_text('<!DOCTYPE article SYSTEM "https://invalid.example/jats.dtd"><article xml:lang="en"><front><article-meta><article-id pub-id-type="doi">10.example/wheat</article-id><title-group><article-title>Wheat irrigation</article-title></title-group><permissions><license>CC BY 4.0</license></permissions></article-meta></front><body><sec><title>Conditions</title><p>Do not apply -1.5 kg; soil measurements use m².</p><table-wrap><caption><p>Field conditions</p></caption><table><tr><th>Rate</th><th>Unit</th></tr><tr><td>1.5</td><td>kg/ha</td></tr></table><table-wrap-foot><p>Only in experimental wheat fields.</p></table-wrap-foot></table-wrap><p>Last paragraph retained.</p></sec></body></article>')
            c,m,kind,original=jats_content(read(p))
            for token in ('Do not','-1.5','m²','1.5 | kg/ha','Only in experimental','Last paragraph retained.'):
                self.assertIn(token,c['text'])
            self.assertEqual(m['tables'][0]['rows'][1],['1.5','kg/ha'])
            self.assertIn('<table-wrap>',original)
            for span in m['source_positions']:
                self.assertTrue(c['text'][span['char_start']:span['char_end']])


class CrossSnapshotTests(unittest.TestCase):
    def test_exact_duplicate_and_work_family_inherit_frozen_test_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);basepath=root/'data/quarantine/full-unification/base/state.sqlite'
            basepath.parent.mkdir(parents=True)
            base=Store(basepath,'base')
            family,group,oldrid,key,alias=[digest(s) for s in ('family','group','old','exact','alias')]
            payload={'content':{'text':'Wheat crop cultivation.'},'dedup':{'work_aliases':[alias]},'quality':{'terminal_state':'needs_review'}}
            base.db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',(oldrid,'base',family,key,'needs_review',1,0,Store.pack(payload)))
            base.db.execute('INSERT INTO exact_groups VALUES(?,?)',(key,oldrid))
            base.db.execute('INSERT INTO aliases VALUES(?,?)',(alias,family))
            base.db.execute('INSERT INTO split_groups VALUES(?,?,?,?)',(family,group,'test',1))
            base.close();sha=file_hash(basepath)
            fresh=Store(root/'new.sqlite','new')
            newfamily,rid=digest('newfamily'),digest('new')
            fresh.db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',(rid,'new',newfamily,key,'needs_review',0,0,Store.pack(payload)))
            fresh.db.execute('INSERT INTO split_groups VALUES(?,?,?,?)',(newfamily,newfamily,'train',0))
            cfg=deepcopy(CFG);cfg['inputs']['baseline_snapshots']=[{'path':basepath.relative_to(root).as_posix(),'sha256':sha}]
            reconcile(root,cfg,fresh);constrain_splits(fresh)
            self.assertTrue(external_exact(fresh,rid))
            self.assertEqual(fresh.db.execute('SELECT group_id,split,benchmark FROM split_groups').fetchone(),(group,'test',1))
            fresh.close()
            self.assertEqual(file_hash(basepath),sha)


if __name__=='__main__':unittest.main()
