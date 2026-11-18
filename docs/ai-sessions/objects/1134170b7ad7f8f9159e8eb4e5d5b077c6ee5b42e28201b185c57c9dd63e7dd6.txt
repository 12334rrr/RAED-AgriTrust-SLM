from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import run_codex_data_preparation as baseline
saved=(baseline.GEN,baseline.CHECK)
import run_codex_knowledge_review as reviewer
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


if __name__=='__main__':unittest.main()
