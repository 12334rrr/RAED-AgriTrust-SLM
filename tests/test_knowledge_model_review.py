from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_codex_data_preparation as baseline
saved=(baseline.GEN,baseline.CHECK)
import run_codex_knowledge_review as reviewer
import run_r1_pmc_source_review as expanded
baseline.GEN,baseline.CHECK=saved


class KnowledgeEvidenceTests(unittest.TestCase):
    text='The wheat trial observed a lower water demand at the specified site.'

    def item(self):
        return dict(verdict='supported_in_scope',role='research_finding',scope='specified wheat trial only',
          agricultural=True,standalone=True,scope_valid=True,safety_valid=True,
          claims=[dict(claim='A trial observation',quote='observed a lower water demand')])

    def test_literal_claim_coordinates(self):
        item=self.item();self.assertIsNone(reviewer.validate(item,self.text))
        c=item['claims'][0];self.assertEqual(self.text[c['start']:c['end']],c['quote'])

    def test_missing_or_wrong_quote_not_accepted(self):
        for quote in ('','observed lower water demand','wheat'):
            item=self.item();item['claims'][0]['quote']=quote
            with self.subTest(quote=quote):self.assertEqual(reviewer.validate(item,self.text),'quote_not_in_source')

    def test_unsafe_or_out_of_scope_not_accepted(self):
        for key in ('agricultural','standalone','scope_valid','safety_valid'):
            item=self.item();item[key]=False
            with self.subTest(key=key):self.assertEqual(reviewer.validate(item,self.text),'model_rejected')

    def test_metadata_and_missing_scope_do_not_inflate_r1(self):
        for key,value in (('role','metadata'),('scope',''),('claims',[])):
            item=self.item();item[key]=value
            with self.subTest(key=key):self.assertEqual(reviewer.validate(item,self.text),'incomplete_scope_or_claims')


class ExpandedAdmissionTests(unittest.TestCase):
    def test_source_replay_rejects_modified_bytes_and_changed_membership(self):
        record = dict(chunk_id='stable-chunk', text='Reported result in the study.',
                      text_sha256=expanded.text_hash('Reported result in the study.'))
        raw = json.dumps(dict(record=record)).encode()
        checksum = sha256(raw).hexdigest()
        stream = BytesIO(b'head' + raw)
        self.assertEqual(expanded.source_row(stream, 'stable-chunk', 4, len(raw), checksum)['record'], record)
        with self.assertRaisesRegex(ValueError, 'identity changed'):
            expanded.source_row(stream, 'other-chunk', 4, len(raw), checksum)
        with self.assertRaisesRegex(ValueError, 'row changed'):
            expanded.source_row(BytesIO(b'head' + raw[:-1] + b'!'), 'stable-chunk', 4, len(raw), checksum)

    def test_admission_excludes_heldout_and_requires_same_index_permission(self):
        record = dict(split='train', source_family='original', license='CC-BY-4.0',
                      source_id='pmc-source', upstream_locator={'type': 'jats_xml'},
                      rights_decision_ref='license-decision')
        row = dict(record=record, state='machine_screened_pending_semantics', reasons=[],
                   source_span_verified=True, source_math_checked=True, permission={
                       'purposes': {'index': {'eligible': True}}, 'decision_ref': 'license-decision'})
        self.assertTrue(expanded.verify_screen(row, set()))
        self.assertFalse(expanded.verify_screen(row, {'original'}))
        wrong = deepcopy(row)
        wrong['permission']['decision_ref'] = 'different-source-license'
        self.assertFalse(expanded.verify_screen(wrong, set()))
        record['split'] = 'test'
        self.assertFalse(expanded.verify_screen(row, set()))


if __name__=='__main__':unittest.main()
