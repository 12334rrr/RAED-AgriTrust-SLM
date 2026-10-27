import unittest
from raed_agritrust.coverage_audit import mentions,known_qa_source,document_co_mentions


class CoverageMentionTests(unittest.TestCase):
    def test_general_xinjiang_is_not_south_xinjiang(self):
        tags=mentions('Wheat in Xinjiang, with comparison to the Tarim Basin.')
        self.assertIn('xinjiang_literal',tags);self.assertIn('tarim_basin',tags)
        self.assertNotIn('south_xinjiang',tags)

    def test_protected_vegetables_require_both_literal_mentions(self):
        self.assertNotIn('protected_vegetable_co_mentions',mentions('Greenhouse sensor engineering.'))
        self.assertIn('protected_vegetable_co_mentions',mentions('Greenhouse tomato irrigation.'))

    def test_unicode_positions_preserve_original_numbers_units_and_negation(self):
        text='南疆小麦不得按0.5 mg/m²直接推为处方。'
        found=mentions(text);span=found['south_xinjiang'][0]
        self.assertEqual(text[span['start']:span['end']],'南疆')
        self.assertIn('wheat',found);self.assertIn('不得按0.5 mg/m²',text)

    def test_legacy_attribution_string_is_not_guessed_as_a_mapping(self):
        self.assertFalse(known_qa_source({'source_attribution':'legacy credit string'}))
        self.assertTrue(known_qa_source({'source_id':'disc-mxode-chinese-qa-afaf','source_attribution':'legacy'}))
        self.assertFalse(known_qa_source({'source_attribution':{'canonical_url':'https://example.test/'}}))

    def test_document_intersection_does_not_require_one_chunk_or_mix_documents(self):
        result=document_co_mentions({'south_xinjiang':{'doc-a'},'wheat':{'doc-a'},'cotton':{'doc-b'},
                                     'protected_structure':{'doc-a'},'vegetable':{'doc-a'}})
        self.assertEqual(result['wheat'],1);self.assertEqual(result['cotton'],0)
        self.assertEqual(result['protected_vegetable_co_mentions'],1)
