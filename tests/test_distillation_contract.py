from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest
from raed_agritrust.data_pipeline.contract import seal,text_hash
from raed_agritrust.distillation_contract import VERSION,audit_sample,audit_jsonl

class ContractTests(unittest.TestCase):
    def setUp(self):
        text='Rice yield increased by 10 kg under irrigation.'
        self.e=dict(chunk_id='c',text=text,doc_version='doc-hash',source_hash='raw-hash',text_sha256=text_hash(text),snapshot_id='frozen',source_family='family',split='train',artifact_kind='independent_original_evidence',rights={p:{'eligible':True,'evidence_ref':'fixture-permission-proof'} for p in ('train','distill','external_teacher')})
        self.s=dict(schema_version=VERSION,sample_id='s',source_family='family',split='train',snapshot_id='frozen',question='What does the evidence say about rice yield?',confirmed_conditions={'irrigation':'stated'},context_chunks=[{k:self.e[k] for k in ('chunk_id','doc_version','source_hash','text_sha256','snapshot_id','source_family','split')}],decision='answer',answer=text,claims=[dict(claim_id='claim1',text=text,citations=[dict(chunk_id='c',doc_version='doc-hash',evidence_span=text,position=dict(start=0,end=len(text),coordinate_system='original_unicode_characters'))])],missing_information=[],safety_flags=[],teacher_provider='mock',synthetic=True,model_or_endpoint='fixture',model_revision_if_available=None,prompt_hash='fixture-prompt-hash',generation_parameters={'temperature':0},generated_at='2026-01-01T00:00:00+00:00',usage={'input_tokens':3,'output_tokens':4},cost={'amount_micro':0,'currency':'CNY','rate_version':'mock','request_id':'fixture'},validator_versions={'contract':VERSION},review_status='pending_expert_review')
        seal(self.s)
    def audit(self,s=None,e=None,excluded=()):return audit_sample(s or self.s,{'c':e or self.e},excluded)
    def test_positive_provenance_never_claims_formal_or_semantic_support(self):
        r=self.audit();self.assertTrue(r['mechanical_pass']);self.assertFalse(r['formal_r3_eligible']);self.assertEqual(r['semantic_support'],'not_measured')
    def test_changed_source_text_hash_version_and_nfkc_coordinate_fail(self):
        for key,val in (('text','changed'),('doc_version','new'),('source_hash','changed'),('snapshot_id','new')):
            r=self.audit(e=dict(self.e,**{key:val}));self.assertFalse(r['mechanical_pass'])
        s=deepcopy(self.s);s['claims'][0]['citations'][0]['position']['coordinate_system']='nfkc_normalized_unicode_characters';seal(s)
        self.assertFalse(self.audit(s)['mechanical_pass'])
    def test_wrong_span_and_missing_citation_are_quarantined(self):
        s=deepcopy(self.s);s['claims'][0]['citations'][0]['evidence_span']='Wheat yield increased by 10 kg';seal(s)
        self.assertFalse(self.audit(s)['mechanical_pass'])
        s['claims'][0]['citations']=[];seal(s);self.assertFalse(self.audit(s)['mechanical_pass'])
    def test_same_number_different_subject_does_not_prove_support(self):
        s=deepcopy(self.s);s['claims'][0]['text']='Wheat yield increased by 10 kg';seal(s)
        r=self.audit(s);self.assertFalse(r['formal_r3_eligible']);self.assertEqual(r['semantic_consistency'],'not_measured')
    def test_test_family_qa_evidence_unknown_rights_do_not_pass(self):
        self.assertFalse(self.audit(excluded={'family'})['mechanical_pass'])
        for e in (dict(self.e,split='test'),dict(self.e,artifact_kind='ordinary_qa'),dict(self.e,rights={})):
            self.assertFalse(self.audit(e=e)['mechanical_pass'])
    def test_missing_core_fields_hash_and_usage(self):
        s=deepcopy(self.s);s.pop('model_revision_if_available');seal(s);self.assertFalse(self.audit(s)['mechanical_pass'])
        s=deepcopy(self.s);s['answer']='changed';self.assertFalse(self.audit(s)['mechanical_pass'])
        s=deepcopy(self.s);s['usage']={};seal(s);self.assertFalse(self.audit(s)['mechanical_pass'])
    def test_nonanswer_must_explain_missing_information(self):
        s=deepcopy(self.s);s['decision']='clarify';s['claims']=[];seal(s)
        self.assertFalse(self.audit(s)['mechanical_pass'])
        s['missing_information']=['irrigation status'];seal(s);self.assertTrue(self.audit(s)['mechanical_pass'])
    def test_stream_duplicates_not_independent_samples(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);s=root/'s';e=root/'e';s.write_text((json.dumps(self.s)+'\n')*2);e.write_text(json.dumps(self.e)+'\n')
            counts=audit_jsonl(s,e,root/'out');self.assertEqual(counts,dict(rows=2,mechanical_candidates=1,quarantined=1,formal_R3=0))

    def test_multiple_train_families_allowed_but_any_test_family_blocks(self):
        e=dict(self.e,chunk_id='d',source_family='other')
        s=deepcopy(self.s);s['context_chunks'].append({k:e[k] for k in ('chunk_id','doc_version','source_hash','text_sha256','snapshot_id','source_family','split')});seal(s)
        self.assertTrue(audit_sample(s,{'c':self.e,'d':e})['mechanical_pass'])
        self.assertFalse(audit_sample(s,{'c':self.e,'d':e},{'other'})['mechanical_pass'])
        s['snapshot_id']='different';seal(s)
        self.assertFalse(audit_sample(s,{'c':self.e,'d':e})['mechanical_pass'])

    def test_invalid_json_and_nonobject_are_quarantined(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'s').write_text('not-json\n[]\n');(p/'e').write_text(json.dumps(self.e)+'\n')
            r=audit_jsonl(p/'s',p/'e',p/'out');self.assertEqual(r['quarantined'],2);self.assertEqual(r['formal_R3'],0)

    def test_source_mutation_during_run_prevents_report(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'s').write_text(json.dumps(self.s)+'\n');(p/'e').write_text(json.dumps(self.e)+'\n')
            def mutate(*args):
                (p/'e').write_text('changed')
                return audit_sample(*args)
            with patch('raed_agritrust.distillation_contract.audit_sample',side_effect=mutate):
                with self.assertRaises(ValueError):audit_jsonl(p/'s',p/'e',p/'out')
            self.assertFalse((p/'out/report.json').exists())
