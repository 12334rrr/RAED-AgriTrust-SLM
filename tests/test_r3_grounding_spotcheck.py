"""Regression checks for the diagnostic evidence and sampling gate."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from run_r3_grounding_spotcheck import stratified, supported


class GroundingSpotcheckTests(unittest.TestCase):
    def test_diagnostic_rejects_unlocatable_and_omitted_claims(self):
        source = 'A field observation in the named plot'
        item = dict(source=source, claims=[dict(index=1)])
        claim = dict(index=1, verdict='supported', quote='field observation')
        review = dict(claims=[claim], omitted_core_claim=False, decision_supported=True, reason='观察范围一致')
        self.assertTrue(supported(item, review))
        self.assertFalse(supported(item, dict(review, omitted_core_claim=True)))
        self.assertIsNone(supported(item, dict(review, claims=[dict(claim, quote='invented substring')])))
        self.assertIsNone(supported(item, dict(review, claims=[claim, claim])))

    def test_stratification_keeps_families_unique_including_across_decisions(self):
        a = dict(id='a', family='same', decision='clarify')
        b = dict(id='b', family='same', decision='answer')
        c = dict(id='c', family='other', decision='answer')
        self.assertEqual(stratified({'clarify': [a], 'abstain': [], 'answer': [b, c]}, 'test'), [a, c])
