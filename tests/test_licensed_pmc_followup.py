import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT=Path(__file__).resolve().parents[1]/'scripts/run_licensed_pmc_waves.py'


class LicensedFollowupTests(unittest.TestCase):
    def invoke(self, root, prepare=None):
        spec=importlib.util.spec_from_file_location('licensed_followup_fixture',SCRIPT)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.ROOT=root
        config=root/'config.json';config.write_text(json.dumps(dict(wave_prefix='fixture-pmc',first_wave=12,last_wave=12,
            baseline_corpora=[],upstream_controller_lease='data/interim/upstream/_controller.lock')))
        if prepare:
            prepare(root)
        with patch('sys.argv',['followup','--config',str(config),'--run-id','fixture-followup']),patch.object(module.subprocess,'Popen') as start:
            module.main()
            start.assert_not_called()
        return json.loads((root/'data/interim/fixture-followup/_status.json').read_text())

    def test_no_live_upstream_is_not_restarted(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);result=self.invoke(root)
            self.assertEqual(result['status'],'missing_wave_without_verified_live_upstream')
            self.assertEqual(result['completed'],[])

    def test_partial_output_is_preserved_without_restarting(self):
        def prepare(root):
            prior=root/'data/manifests/fixture-pmc-12-index/consumption.json';prior.parent.mkdir(parents=True)
            prior.write_text(json.dumps(dict(base_run='fixture-pmc-12-normalized',output_id='fixture-pmc-12-index',indexed_id_coverage=1.0)))
            partial=root/'data/manifests/fixture-pmc-12-licensed-v2-index';partial.mkdir();(partial/'keep.txt').write_text('original failure evidence')
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);result=self.invoke(root,prepare)
            self.assertEqual(result['status'],'partial_output_requires_explicit_recovery')
            self.assertEqual((root/'data/manifests/fixture-pmc-12-licensed-v2-index/keep.txt').read_text(),'original failure evidence')

    def test_mismatched_upstream_manifest_is_refused(self):
        def prepare(root):
            prior=root/'data/manifests/fixture-pmc-12-index/consumption.json';prior.parent.mkdir(parents=True)
            prior.write_text(json.dumps(dict(base_run='wrong-normalized',output_id='fixture-pmc-12-index',indexed_id_coverage=1.0)))
        with tempfile.TemporaryDirectory()as directory:
            with self.assertRaisesRegex(ValueError,'complete matching index'):
                self.invoke(Path(directory),prepare)
