import json,tempfile,unittest
import sqlite3
from pathlib import Path
from unittest.mock import patch
from raed_agritrust import evaluation_reservations as reservation_module
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.data_pipeline.contract import digest,seal
from raed_agritrust.evaluation_reservations import build,load_active,audit_training
from tests import test_distillation_contract as fixtures


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve()

    def release(self,name,families):
        d=self.root/'data/eval'/name;d.mkdir(parents=True);rows=[dict(source_family=f,item_id=str(i))for i,f in enumerate(families)]
        (d/'items.jsonl').write_text(''.join(json.dumps(r)+'\n'for r in rows));dump(d/'manifest.json',dict(items_sha256=digest(rows),eval_source_families=sorted(set(families))))
        return d/'manifest.json'

    def activate(self,ref):
        p=self.root/'data/manifests/active-evaluation-reservations.json';p.parent.mkdir(parents=True,exist_ok=True);dump(p,dict(manifest=ref))

    def test_union_and_prior_quarantined_versions_remain_reserved(self):
        a=self.release('old',['old','shared']);b=self.release('new',['shared','new'])
        self.activate(build(self.root,[a,b],'reservation-one'))
        self.assertEqual(load_active(self.root)[0],{'old','shared','new'})
        c=self.release('next',['next']);ref=build(self.root,[c],'reservation-two');self.activate(ref)
        self.assertEqual(load_active(self.root)[0],{'old','shared','new','next'})
        self.assertEqual(len(json.loads((self.root/ref['path']).read_text())['versions']),3)

    def test_missing_registry_changed_release_and_forged_hash_fail(self):
        with self.assertRaises(ValueError):load_active(self.root)
        p=self.release('old',['old']);self.activate(build(self.root,[p],'reservation-one'))
        (p.parent/'items.jsonl').write_text('tampered')
        with self.assertRaises(ValueError):load_active(self.root)
        p=self.release('bad',['bad']);m=json.loads(p.read_text());m['items_sha256']='0'*64;dump(p,m)
        with self.assertRaises(ValueError):build(self.root,[p],'reservation-bad')

    def test_cli_guard_cannot_be_disabled_by_empty_extra_exclusions(self):
        p=self.release('heldout',['family']);self.activate(build(self.root,[p],'reservation-one'))
        helper=fixtures.ContractTests();helper.setUp();sample=helper.s;evidence=helper.e
        s=self.root/'samples.jsonl';e=self.root/'evidence.jsonl';extra=self.root/'extra.json';s.write_text(json.dumps(sample)+'\n');e.write_text(json.dumps(evidence)+'\n');dump(extra,[])
        code=self.root/'reservation-implementation.py';code.write_bytes(Path(reservation_module.__file__).read_bytes())
        with patch.object(reservation_module,'__file__',str(code)):r=audit_training(self.root,s,e,self.root/'audit',extra)
        self.assertEqual(r['mechanical_candidates'],0);self.assertEqual(r['quarantined'],1)
        self.assertIn('frozen_eval_family',(self.root/'audit/quarantined.jsonl').read_text())
        self.assertEqual(r['formal_R3'],0)

    def test_teacher_selection_excludes_reserved_train_sources_before_requests(self):
        from raed_agritrust.auto_release.teacher_pilot import _select_chunks
        text='水稻田间排水需要结合土壤条件及观察结果审慎判断。'*5
        rows=[dict(chunk_id=k,record_id=k,source_family=k,split='train',text=text)for k in ('heldout','allowed')]
        p=self.root/'corpus.jsonl';p.write_text(''.join(json.dumps(r)+'\n'for r in rows))
        with sqlite3.connect(':memory:')as db:
            db.execute('CREATE TABLE e(rid TEXT,sid TEXT,ok TEXT)');db.executemany('INSERT INTO e VALUES(?,?,?)',[(r['record_id'],'s','11')for r in rows])
            self.assertEqual({r['source_family']for r in _select_chunks(p,db,{'s'},5,'fixture',{'heldout'})},{'allowed'})

    def test_missing_registry_never_constructs_a_teacher(self):
        from raed_agritrust.auto_release.teacher_pilot import run_pilot
        with patch('raed_agritrust.auto_release.teacher_pilot.load_env',return_value={'RAED_TEACHER_ENABLED':'true'}),patch('raed_agritrust.auto_release.teacher_pilot._build_client')as client:
            with self.assertRaisesRegex(ValueError,'registry required'):run_pilot(self.root,{'teacher_route':{'pilot_authorization':{'authorized':True}}},{})
            client.assert_not_called()
