import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust import data_completion as dc
from raed_agritrust.auto_release.protocol import purpose_decision_v2

class CompletionTests(unittest.TestCase):
    def test_rights_unknown_and_false_cannot_release(self):
        for rights in ({}, {'index': {'eligible':False,'reason_codes':[]}}, {'index': {'eligible':'yes'}}):
            result=purpose_decision_v2(rights_purposes=rights,state='content_candidate',benchmark=False,risk=0)
            self.assertFalse(result['index']['eligible'])
        result=purpose_decision_v2(rights_purposes={'index':{'eligible':True,'reason_codes':[]}},state='content_candidate',benchmark=False,risk=0)
        self.assertTrue(result['index']['eligible'])
        self.assertFalse(result['train']['eligible'])

    def test_script_does_not_forge_corrected_language(self):
        r=dc.language_disposition('Исследование пшеницы и ячменя','en')
        self.assertTrue(r['conflict']);self.assertFalse(r['supported'])
        self.assertIsNone(r['resolved_language'])

    def test_frozen_bytes_and_mtime_detected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'evidence';p.write_text('original')
            ref=dc.binding(root,p);dc.verify_binding(root,ref)
            p.write_text('modified')
            with self.assertRaises(ValueError): dc.verify_binding(root,ref)

    def test_no_review_is_not_expert_verified(self):
        self.assertEqual(dc.review_verdict({},[],{},'hash'),'pending_expert_review')
        with self.assertRaises(ValueError):
            dc.review_verdict({},[{'reviewer':'AI'}],{},'hash')

    def test_pesticide_requires_independent_two_and_bound_version(self):
        roster={r:dict(role='domain_expert',authorization_evidence='controlled-roster-evidence') for r in ('a','b')}
        reviews=[dict(reviewer=r,item_sha256='hash',reviewed_at='2026-11-03',basis='explicit source and label verification',decision='accept') for r in ('a','b')]
        item={'pesticide_safety':True}
        self.assertEqual(dc.review_verdict(item,reviews[:1],roster,'hash'),'pending_expert_review')
        self.assertEqual(dc.review_verdict(item,reviews,roster,'hash'),'expert_verified')
        with self.assertRaises(ValueError): dc.review_verdict(item,reviews,roster,'changed')
        with self.assertRaises(ValueError): dc.review_verdict(item,[reviews[0]]*2,roster,'hash')

    def test_original_test_evidence_only_in_special_index(self):
        row=dict(artifact_kind='independent_original_evidence',source_family='held',split='test',index_rights_ref='rights',quality_evidence_ref='quality')
        self.assertTrue(dc.route_evidence(row,'evaluation_index',{'held'}))
        for role in ('train','production_index'):
            with self.assertRaises(ValueError):dc.route_evidence(row,role,{'held'})
        for kind in ('test_question','gold_answer','answer_explanation','paraphrase'):
            with self.assertRaises(ValueError): dc.route_evidence(dict(row,artifact_kind=kind),'evaluation_index',{'held'})

    def test_forged_counts_do_not_pass_acceptance(self):
        with tempfile.TemporaryDirectory() as td:
            import sqlite3
            root=Path(td);db=sqlite3.connect(root/'qualification.sqlite');db.execute('CREATE TABLE qualification(cid TEXT)');db.execute("INSERT INTO qualification VALUES('a')");db.commit();db.close()
            inv=root/'data_inventory.json';dc.dump(inv,dict(counts={'engineering_chunks':1},r4_candidates=590,r4_pesticide=130,formal_R1=1000000,formal_R3=20000,formal_R4=590))
            m=root/'manifest.json';dc.dump(m,dict(schema_version=dc.VERSION,inputs=[],outputs=[dc.binding(root,inv),dc.binding(root,root/'qualification.sqlite')],inventory_path='data_inventory.json'))
            r=dc.accept(root,m);self.assertNotEqual(r['status'],'passed');self.assertEqual(r['R1']['qualified'],0)
            inv.write_text('{}')
            with self.assertRaises(ValueError): dc.accept(root,m)

class TeacherGateTests(unittest.TestCase):
    def test_closed_gate_never_constructs_either_provider(self):
        from unittest.mock import patch
        from raed_agritrust.auto_release.teacher_pilot import _build_client
        for gate in ('false','','yes','1'):
            with patch('raed_agritrust.auto_release.teacher_pilot.ArkClient') as ark, patch('raed_agritrust.auto_release.teacher_pilot.DeepSeekClient') as ds:
                with self.assertRaises(ValueError):_build_client({'teacher_route':{}},{'RAED_TEACHER_ENABLED':gate})
                ark.assert_not_called();ds.assert_not_called()

    def test_test_chunks_excluded_from_teacher_selection(self):
        import sqlite3
        from raed_agritrust.auto_release.teacher_pilot import _select_chunks
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'corpus';row=dict(record_id='r',chunk_id='c',split='test',text='水稻农业灌溉技术'*20)
            p.write_text(json.dumps(row)+'\n')
            db=sqlite3.connect(':memory:');db.execute('CREATE TABLE e(rid TEXT,sid TEXT,ok TEXT)');db.execute("INSERT INTO e VALUES('r','s','111111')")
            self.assertEqual(_select_chunks(p,db,{'s'},5,'seed'),[])
            db.close()

class ExpertImportTests(unittest.TestCase):
    def test_empty_reviews_import_pending_and_refuse_overwrite(self):
        from raed_agritrust.expert_reviews import import_reviews
        from raed_agritrust.data_pipeline.contract import digest
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();item={'item_id':'i','pesticide_safety':True}
            package=root/'packet';package.write_text(json.dumps(dict(item=item,item_sha256=digest(item)))+'\n')
            reviews=root/'reviews';reviews.write_text('');roster=root/'roster';roster.write_text('{}')
            result=import_reviews(root,package,reviews,roster,root/'output')
            self.assertEqual(result[0]['review_status'],'pending_expert_review')
            with self.assertRaises(FileExistsError):import_reviews(root,package,reviews,roster,root/'output')
            package.write_text(json.dumps(dict(item=item,item_sha256='forged'))+'\n')
            with self.assertRaises(ValueError):import_reviews(root,package,reviews,roster,root/'other')
