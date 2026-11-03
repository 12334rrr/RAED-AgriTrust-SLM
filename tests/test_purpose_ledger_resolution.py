import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.data_pipeline.contract import file_hash

spec=importlib.util.spec_from_file_location('purpose_audit',Path(__file__).resolve().parents[1]/'scripts/audit_active_purpose_rights.py')
audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)

class ResolutionTests(unittest.TestCase):
    def test_legacy_nested_links_are_bound_and_mutation_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();ledger=root/'ledger.json';ledger.write_text('{"records":[]}')
            prior=root/'prior.json';prior.write_text(json.dumps({'inputs':{'v2_ledger':{'path':'ledger.json','sha256':file_hash(ledger)}}}))
            current=root/'current.json';current.write_text(json.dumps({'inputs':{'consumption':{'path':'prior.json','sha256':file_hash(prior)}}}))
            ref=dict(consumption_path='current.json',consumption_sha256=file_hash(current))
            lp,trace=audit.resolve_ledger(root,ref)
            self.assertEqual(lp,ledger);self.assertEqual(len(trace),2)
            ledger.write_text('{"records":[{}]}')
            with self.assertRaises(ValueError):audit.resolve_ledger(root,ref)
    def test_unknown_chain_does_not_search_unrelated_ledgers(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();p=root/'consumption.json';p.write_text('{}')
            self.assertIsNone(audit.resolve_ledger(root,dict(consumption_path=p.name,consumption_sha256=file_hash(p)))[0])
