"""Catch scope and citation regressions in the R4 model candidate path."""
from copy import deepcopy
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from publish_r4_model_candidate_bundle import check_disposition, validate_record
from run_codex_r4_general import check_generated, convert
from raed_agritrust.data_pipeline.contract import text_hash


class R4GeneralCandidateTests(unittest.TestCase):
    def setUp(self):
        text = 'In this trial, wheat growth was monitored from 20 days after emergence.'
        self.source = {'id': 'example', 'dimension': 'numeric_unit', 'origin': 'pmc-001',
                       'prior_item_id': None, 'record': {
                           'text': text, 'source_family': 'local-family', 'chunk_id': 'chunk',
                           'source_hash': 'sha', 'doc_version': 'version', 'char_start': 10,
                           'char_end': 10 + len(text), 'source_attribution': {}, 'license': 'CC-BY-4.0',
                       }}
        self.proposal = dict(id='example', question='小麦试验在出苗后多久开始监测生长？',
                             reference_answer='该试验从出苗后20天开始。', basis='核对监测起点',
                             skip=False, decision='answer', refusal_reason='', missing_conditions=[],
                             claims=[dict(claim='出苗后20天', quote='from 20 days after emergence')])

    def test_literal_coordinates_and_audit_split_must_match(self):
        reason, proposal = check_generated(self.proposal, self.source)
        self.assertIsNone(reason)
        result = convert(self.source, proposal, dict(reason='原文明确记录'), 'packet', 'model')
        self.assertEqual(validate_record(result), ['numeric_unit'])
        self.assertEqual(result['gold_evidence'], [])
        self.assertFalse(result['formal_R4_qualified'])
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE release_keys(origin,item,family,split,exact,verdict)')
        db.execute("INSERT INTO release_keys VALUES('pmc-001-quarantine','chunk','local-family','train',?,?)",
                   (text_hash(self.source['record']['text']), 'quarantine_cross_split_component'))
        with self.assertRaisesRegex(ValueError, 'ambiguous original'):
            check_disposition(db, result)
        db.execute("UPDATE release_keys SET split='test'")
        self.assertEqual(check_disposition(db, result), 'quarantine_cross_split_component')

    def test_unsupported_quote_and_refusal_claims_are_rejected(self):
        proposal = deepcopy(self.proposal)
        proposal['claims'][0]['quote'] = 'from 30 days after emergence'
        self.assertEqual(check_generated(proposal, self.source)[0], 'unbound_literal_quote')
        proposal.update(decision='clarify', refusal_reason='未报告其他品种', missing_conditions=['品种'])
        self.assertEqual(check_generated(proposal, self.source)[0], 'unbound_refusal')
        proposal['claims'] = []
        self.assertIsNone(check_generated(proposal, self.source)[0])
