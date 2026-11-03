import importlib.util,io,json,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from raed_agritrust.dashboard.evidence_roles import current
from raed_agritrust.dashboard.data import DashboardError
from raed_agritrust.data_completion import dump,binding
from tests import test_evidence_roles as role_fixtures


class RoleDashboardTests(unittest.TestCase):
    def fixture(self):
        helper=role_fixtures.EvidenceRoleTests();self.addCleanup(helper.doCleanups)
        f,m,base,dest,ref=helper.fixture();root=f.root
        dump(dest/'report.json',dict(by_role={'original_evidence':{'chunks':1},'ordinary_qa':{'chunks':1}},r1_source_role_candidate_upper_bound=1,r1_minimum_gap_before_other_quality_losses=999999))
        rm=json.loads((dest/'manifest.json').read_text());rm['outputs'].append(binding(root,dest/'report.json'));dump(dest/'manifest.json',rm)
        ptr=root/'data/manifests/active-consolidated-index.json';dump(ptr,dict(run_id='view-fixture',consumption_path='data/manifests/view-fixture/consumption.json',consumption_sha256=binding(root,root/'data/manifests/view-fixture/consumption.json')['sha256']))
        dump(root/'data/manifests/active-evidence-roles.json',dict(schema_version='active-evidence-roles-v1',manifest=binding(root,dest/'manifest.json')))
        return root,dest

    def test_summary_and_real_scoped_search_do_not_call_qa_original_authority(self):
        root,_=self.fixture();summary=current(root)
        self.assertEqual(summary['engineering_chunks'],2);self.assertEqual(summary['r1_source_role_candidate_upper_bound'],1);self.assertEqual(summary['formal_R1'],0)
        self.assertEqual(current(root,'yield','original_evidence')['results'],[])
        self.assertEqual(len(current(root,'yield','ordinary_qa')['results']),1)
        with self.assertRaises(DashboardError):current(root,scope="original_evidence' OR 1=1")

    def test_rebound_wrong_snapshot_is_rejected(self):
        root,dest=self.fixture();rm=json.loads((dest/'manifest.json').read_text());rm['corpus_sha256']='0'*64;dump(dest/'manifest.json',rm)
        dump(root/'data/manifests/active-evidence-roles.json',dict(manifest=binding(root,dest/'manifest.json')))
        with self.assertRaises(DashboardError):current(root)

    def test_old_demo_never_indexes_raw_unlicensed_or_damaged_files(self):
        path=Path(__file__).resolve().parents[1]/'scripts/query_knowledge.py';spec=importlib.util.spec_from_file_location('controlled_knowledge_query',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory()as td:
            root=Path(td);raw=root/'data/raw/external/nongzhi';raw.mkdir(parents=True)
            (raw/'search_results.jsonl').write_text(json.dumps({'title':'Unreviewed wheat source','abstract':'Never approved for index.'})+'\n')
            with patch.object(module,'REPO',root):
                self.assertEqual(module.load_docs(),[])
                output=io.StringIO()
                with patch('sys.argv',['query_knowledge.py','wheat']),redirect_stdout(output):self.assertEqual(module.main(),2)
                data=json.loads(output.getvalue());self.assertEqual(data['status'],'not_ready');self.assertNotIn('results',data)
