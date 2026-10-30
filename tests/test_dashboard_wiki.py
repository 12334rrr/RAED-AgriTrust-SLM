import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from raed_agritrust.dashboard.data import DashboardError
from raed_agritrust.dashboard.wiki import page,detail,overview
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.store import Store


class WikiDashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.run='synthetic-wiki-parsed';self.db=self.root/'data/quarantine/wiki-parsed'/self.run/'records.sqlite';self.db.parent.mkdir(parents=True)
        self.text='农业🌱 '+('Do not change 2.5 mg/L. '*1100)+'Last sentence.'
        self.row=dict(record_id='a'*64,title='Synthetic wheat',language='zh',source_text=self.text,
                      source_attribution={'revision_url':'https://example.org/revision'},source_hash='b'*64,parent_doc_version='c'*64,
                      state='parsed_with_unresolved_structures',parsed=dict(text=self.text,source_node_coverage=1.0,
                      unresolved_template_count=1,tables=[{'rows':[['2.5 ha']]}],references=[{'name':'a'}],templates=[{'name':'unknown'}]))
        with sqlite3.connect(self.db)as db:
            db.execute('CREATE TABLE records(id TEXT PRIMARY KEY,language TEXT,title TEXT,source_chars INTEGER,parsed_chars INTEGER,templates INTEGER,tables INTEGER,state TEXT,payload BLOB)')
            db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?)',('a'*64,'zh',self.row['title'],len(self.text),len(self.text),1,1,self.row['state'],Store.pack(self.row)))
        mp=self.root/'data/manifests'/self.run/'consumption.json';mp.parent.mkdir(parents=True)
        mp.write_text(json.dumps(dict(schema_version='wiki-structured-parse-release-v1',run_id=self.run,database_path=str(self.db.relative_to(self.root)),database_sha256=file_hash(self.db),counts={'parsed_records':1},issue_record_counts={},at='fixture')))
        ap=self.root/'docs/research/fixture/audit.json';ap.parent.mkdir(parents=True);ap.write_text(json.dumps(dict(status='passed',database_sha256=file_hash(self.db))))
        (self.root/'data/manifests/active-wiki-parsed.json').write_text(json.dumps(dict(run_id=self.run,consumption_path=str(mp.relative_to(self.root)),consumption_sha256=file_hash(mp),audit_path=str(ap.relative_to(self.root)),audit_sha256=file_hash(ap))))

    def test_full_source_and_parsed_body_are_accessible_without_silent_clipping(self):
        for mode in ('source','parsed'):
            result=[];offset=0
            while True:
                d=detail(self.root,'a'*64,mode,offset,10000,self.run);result.append(d['content'])
                if d['next_offset']is None:break
                offset=d['next_offset']
            self.assertEqual(''.join(result),self.text)
        self.assertEqual(detail(self.root,'a'*64,'json')['record'],self.row)

    def test_paging_filters_structures_and_frozen_version(self):
        self.assertEqual(page(self.root,q='wheat')['total'],1)
        self.assertEqual(page(self.root,language='en')['items'],[])
        self.assertEqual(detail(self.root,'a'*64,'tables')['content'],self.row['parsed']['tables'])
        self.assertEqual(overview(self.root)['formal_R1'],0)
        with self.assertRaises(DashboardError):page(self.root,expected_run='changed')
        with self.assertRaises(DashboardError):detail(self.root,'a'*64,expected_run='changed')

    def test_sentence_pages_reconstruct_every_parsed_character_and_do_not_grant_permission(self):
        pieces=[];offset=0;cursor=0;pages=0
        while True:
            result=detail(self.root,'a'*64,'sentences',offset,20000,self.run)
            self.assertLessEqual(len(result['content']),50)
            self.assertEqual(result['span_coordinate_system'],'frozen_parsed_text_unicode_characters')
            for unit in result['content']:
                self.assertEqual(unit['start'],cursor)
                cursor=unit['end'];pieces.append(unit['text'])
            pages+=1
            if result['next_offset']is None:break
            offset=result['next_offset']
        self.assertGreater(pages,20)
        self.assertEqual(''.join(pieces),self.text)
        self.assertIn('数量不计知识片段',result['reading_scope'])
        self.assertEqual(detail(self.root,'a'*64,'json')['record'],self.row)
        self.assertEqual(len(detail(self.root,'a'*64,'sentences',0,25,self.run)['content']),25)

    def test_unapproved_pointer_or_modified_database_fails_closed(self):
        with self.db.open('ab')as handle:handle.write(b'tamper')
        with self.assertRaises(DashboardError):page(self.root)

    def test_invalid_parameters_and_missing_records_rejected(self):
        for args in ((-1,10),(0,21),(True,10)):
            with self.assertRaises(DashboardError):page(self.root,*args)
        for cid,view,offset,limit in [('invalid','parsed',0,100),('a'*64,'bad',0,100),('a'*64,'parsed',-1,100),('a'*64,'parsed',0,20001)]:
            with self.assertRaises(DashboardError):detail(self.root,cid,view,offset,limit)
        with self.assertRaises(DashboardError):detail(self.root,'f'*64)


if __name__=='__main__':unittest.main()
