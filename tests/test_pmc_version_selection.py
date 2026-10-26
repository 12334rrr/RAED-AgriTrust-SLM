import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/acquire_pmc.py'
SPEC=importlib.util.spec_from_file_location('acquire_pmc_test',SCRIPT)
module=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(module)


class VersionSelectionTests(unittest.TestCase):
    def test_inventory_version_and_checksum_are_bound_without_changing_legacy(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);search=root/'search.json';versions=root/'versions.json'
            search.write_text(json.dumps({'esearchresult':{'count':'1','idlist':['123']}}))
            versions.write_text(json.dumps({'selected_versions':{'123':dict(version=2,metadata_key='metadata/PMC123.2.json',metadata_md5='a'*32)}}))
            plans=[]
            class FakeQueue:
                def __init__(self,root,plan):plans.append(plan)
                def run(self):return dict(verified_objects=0,status='snapshot_complete',objects=[])
            with patch.object(module,'Queue',FakeQueue):
                module.run(root,search,'legacy',root/'legacy-config')
                module.run(root,search,'new',root/'new-config',versions)
            old,new=plans[0]['objects'][0],plans[1]['objects'][0]
            self.assertTrue(old['url'].endswith('PMC123.1.json'))
            self.assertNotIn('expected_md5',old)
            self.assertTrue(new['url'].endswith('PMC123.2.json'))
            self.assertEqual(new['expected_md5'],'a'*32)


if __name__=='__main__':unittest.main()
