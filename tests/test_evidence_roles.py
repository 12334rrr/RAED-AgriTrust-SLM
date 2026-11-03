from contextlib import closing
import json,math,sqlite3,unittest
from pathlib import Path

from raed_agritrust.evidence_roles import classify,RoleView,VERSION
from raed_agritrust.data_completion import binding,dump
from tests import test_selection_view as selected_fixtures


class EvidenceRoleTests(unittest.TestCase):
    def test_source_role_is_not_quality_or_rights_acceptance(self):
        for cls in ('research_abstract','research_fulltext','encyclopedia_background'):
            r=classify(dict(record_type='document',metadata={'evidence_class':cls}))
            self.assertTrue(r['r1_source_role_candidate']);self.assertFalse(r['formal_R1_eligible'])

    def test_unverified_qa_is_not_converted_to_knowledge_by_length_or_crop_words(self):
        for text in ('Wheat grows.', 'Wheat irrigation conditions. '*200):
            r=classify(dict(record_type='qa',content={'text':text},metadata={'evidence_class':'unverified_qa'}))
            self.assertEqual(r['role'],'ordinary_qa');self.assertFalse(r['r1_source_role_candidate'])

    def test_missing_class_metadata_and_web_scope_fail_closed(self):
        for kind,cls in [('document',None),('metadata','research_abstract'),('document','bibliographic_metadata'),('document','unreviewed_web_document'),('qa','research_fulltext')]:
            self.assertFalse(classify(dict(record_type=kind,metadata={'evidence_class':cls}))['r1_source_role_candidate'])

    def test_benchmark_and_nonboolean_flags_never_gain_evidence_role(self):
        for flag in (True,'false',0):
            r=classify(dict(record_type='document',metadata={'evidence_class':'research_fulltext','benchmark_or_eval_origin':flag}))
            self.assertFalse(r['r1_source_role_candidate'])

    def fixture(self):
        fixture=selected_fixtures.SelectionViewTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        manifest,baseview=fixture.view();baseview.close();root=fixture.root
        base=root/'data/processed/acquisition-release/view-fixture';dest=root/'data/processed/roles';dest.mkdir(parents=True)
        with closing(sqlite3.connect(base/'selection.sqlite'))as source,closing(sqlite3.connect(dest/'roles.sqlite'))as db:
            db.execute('CREATE TABLE roles(pkey TEXT PRIMARY KEY,role TEXT,r1_candidate INTEGER)')
            for cid,pkey in source.execute('SELECT cid,pkey FROM selected'):
                qa=cid==fixture.rows[-1]['chunk_id'];db.execute('INSERT INTO roles VALUES(?,?,?)',(pkey,'ordinary_qa' if qa else 'original_evidence',int(not qa)))
            db.commit()
        dump(dest/'manifest.json',dict(schema_version=VERSION,source_snapshot='view-fixture',corpus_sha256=manifest['corpus_sha256'],selection_sha256=manifest['selection_sha256'],outputs=[binding(root,dest/'roles.sqlite')]))
        return fixture,manifest,base,dest,binding(root,dest/'manifest.json')

    def test_role_filter_applies_before_scoring_pagination_and_parent_context(self):
        f,m,base,_,ref=self.fixture();view=RoleView(f.root,m,base,ref);self.addCleanup(view.close)
        self.assertEqual(view.n,1);self.assertEqual(m['index_eligible_chunks'],2)
        self.assertEqual(view.search('yield'),[])
        self.assertEqual(view.page(0,20)[0][0]['chunk_id'],f.rows[-2]['chunk_id'])
        with self.assertRaises(ValueError):view.get(f.rows[-1]['chunk_id'])
        with self.assertRaises(ValueError):view.context(f.rows[-1]['chunk_id'])
        self.assertAlmostEqual(view.search('wheat')[0]['score'],math.log(1+0.5/1.5),places=12)
        qa=RoleView(f.root,m,base,ref,'ordinary_qa');self.addCleanup(qa.close)
        self.assertEqual(qa.n,1);self.assertTrue(qa.search('yield'))

    def test_snapshot_hash_or_scope_drift_is_rejected(self):
        f,m,base,dest,ref=self.fixture()
        with self.assertRaises(ValueError):RoleView(f.root,dict(m,corpus_sha256='0'*64),base,ref)
        with self.assertRaises(ValueError):RoleView(f.root,m,base,ref,"original_evidence' OR 1=1")
        with (dest/'roles.sqlite').open('ab')as out:out.write(b'changed')
        with self.assertRaises(ValueError):RoleView(f.root,m,base,ref)

    def test_empty_role_is_a_valid_empty_view_with_argument_checks(self):
        f,m,base,_,ref=self.fixture();view=RoleView(f.root,m,base,ref,'web_discovery');self.addCleanup(view.close)
        self.assertEqual(view.n,0);self.assertEqual(view.search('wheat'),[]);self.assertEqual(view.page(0,20),( [], None))
        with self.assertRaises(ValueError):view.search('wheat',0)

    def test_incomplete_role_map_is_not_a_silent_selection(self):
        f,m,base,dest,ref=self.fixture()
        with closing(sqlite3.connect(dest/'roles.sqlite'))as db:db.execute('DELETE FROM roles');db.commit()
        rm=json.loads((dest/'manifest.json').read_text());rm['outputs']=[binding(f.root,dest/'roles.sqlite')];dump(dest/'manifest.json',rm)
        with self.assertRaisesRegex(ValueError,'role membership incomplete'):RoleView(f.root,m,base,binding(f.root,dest/'manifest.json'))
