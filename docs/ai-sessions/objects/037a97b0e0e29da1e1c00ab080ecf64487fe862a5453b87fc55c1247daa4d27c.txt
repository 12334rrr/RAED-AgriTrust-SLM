import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust.auto_release.canonical_activation import activate
from raed_agritrust.auto_release.canonical_audit import audit
from raed_agritrust.data_pipeline.contract import file_hash
import test_canonical_audit


class CanonicalActivationTests(unittest.TestCase):
    def prepare(self,root):
        cfg=test_canonical_audit.CanonicalAuditTests().make_release(root);run='fixture-canonical-index'
        output=root/'docs/research/fixture/audit.json';output.parent.mkdir(parents=True)
        output.write_text(json.dumps(audit(root,cfg,run)))
        old=root/'data/manifests/old-index/consumption.json';old.parent.mkdir()
        old.write_text(json.dumps({'fixture':'previous active manifest'}))
        pointer=root/'data/manifests/active-consolidated-index.json'
        pointer.write_text(json.dumps(dict(run_id='old-index',consumption_path=str(old.relative_to(root)),consumption_sha256=file_hash(old))))
        return run,output,pointer

    def test_success_and_advanced_pointer_not_overwritten(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);run,output,pointer=self.prepare(root)
            result=activate(root,run,output,'old-index');self.assertEqual(result['run_id'],run)
            before=pointer.read_bytes()
            with self.assertRaisesRegex(ValueError,'active index advanced'):
                activate(root,run,output,'old-index')
            self.assertEqual(pointer.read_bytes(),before)

    def test_failed_audit_or_physical_tamper_keeps_old_pointer(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);run,output,pointer=self.prepare(root);before=pointer.read_bytes()
            report=json.loads(output.read_text());report['status']='failed';output.write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError,'has not passed'):activate(root,run,output,'old-index')
            self.assertEqual(pointer.read_bytes(),before)
            report['status']='passed';output.write_text(json.dumps(report))
            with(root/'data/processed/acquisition-release'/run/'lookup.sqlite').open('ab')as f:f.write(b'tampered')
            with self.assertRaisesRegex(ValueError,'physical output changed'):activate(root,run,output,'old-index')
            self.assertEqual(pointer.read_bytes(),before)

    def test_existing_partial_run_is_not_restarted(self):
        script=Path(__file__).resolve().parents[1]/'scripts/publish_canonical_index.py'
        spec=importlib.util.spec_from_file_location('canonical_pipeline_fixture',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory).resolve();module.ROOT=root;config=root/'config.json';config.write_text('{}')
            partial=root/'data/manifests/fixture-partial-index';partial.mkdir(parents=True);(partial/'keep.txt').write_text('keep')
            with patch('sys.argv',['publish','--config',str(config),'--run-id','fixture-partial-index',
                '--expected-active-run','old-index','--audit-output',str(root/'docs/research/new/audit.json')]),patch.object(module.subprocess,'Popen')as start:
                module.main();start.assert_not_called()
            self.assertEqual((partial/'keep.txt').read_text(),'keep')
