import unittest
from raed_agritrust.short_context import disposition


class ShortContextTests(unittest.TestCase):
    def make(self,text,parent_text=None,kind='p'):
        body=parent_text if parent_text is not None else text
        a=body.index(text);b=a+len(text)
        c=dict(chunk_id='c',text=text,char_start=a,char_end=b,source_hash='s',doc_version='v')
        p=dict(content={'text':body},metadata={'source_positions':[dict(kind=kind,char_start=a,char_end=b)]},upstream_locator={'type':'jats_xml'})
        return c,p

    def test_short_qa_is_not_joined_or_promoted_to_original_authority(self):
        for text in ('问:小麦需要水吗? 答:需要。','问:稻米是什么? 答:一种粮食。'):
            c,p=self.make(text);r=disposition(c,p,'ordinary_qa')
            self.assertEqual(r['disposition'],'ordinary_qa_not_original_knowledge')
            self.assertTrue(r['whole_available_parent']);self.assertFalse(r['automatic_merge_performed']);self.assertFalse(r['formal_R1'])

    def test_valid_short_sentence_shape_is_not_rejected_by_length(self):
        c,p=self.make('Wheat yield did not change significantly.')
        r=disposition(c,p,'original_evidence');self.assertEqual(r['disposition'],'short_sentence_shape_not_a_quality_failure')
        self.assertEqual(r['factual_accuracy'],'not_measured')

    def test_source_bound_heading_requires_body(self):
        c,p=self.make('Statistical analyses','Statistical analyses\n\nWheat trials were analysed.',kind='title')
        r=disposition(c,p,'original_evidence');self.assertEqual(r['disposition'],'heading_requires_body_context');self.assertFalse(r['whole_available_parent'])

    def test_exact_boilerplate_does_not_capture_research_about_bias(self):
        for text in ('Conflict of Interest\n\nNone declared.','License: CC BY 4.0\nhttp://creativecommons.org/licenses/by/4.0/'):
            c,p=self.make(text);self.assertEqual(disposition(c,p,'original_evidence')['disposition'],'publication_metadata_not_standalone_agronomic_evidence')
        c,p=self.make('Conflict of interest affects crop science.')
        self.assertEqual(disposition(c,p,'original_evidence')['disposition'],'short_sentence_shape_not_a_quality_failure')

    def test_reference_tail_not_a_crop_fact(self):
        c,p=self.make('Sci. Rep.\n6, 27226; doi: 10.1038/srep27226 (2016).')
        self.assertEqual(disposition(c,p,'original_evidence')['disposition'],'citation_or_dataset_link_requires_source_content')

    def test_suspect_numbers_are_never_filled_or_corrected(self):
        text='2007年产值6(X)万元,耕地面积巧8.95公顷。';c,p=self.make(text);r=disposition(c,p,'original_evidence')
        self.assertTrue(r['suspect_numeric_surface']);self.assertFalse(r['numeric_repair_performed']);self.assertEqual(c['text'],text)

    def test_span_drift_or_unflagged_long_rows_fail(self):
        c,p=self.make('Wheat grows.');c['text']='Changed.'
        with self.assertRaises(ValueError):disposition(c,p,'original_evidence')
        c,p=self.make('Wheat grows. '*10)
        with self.assertRaises(ValueError):disposition(c,p,'original_evidence')

    def test_wiki_upstream_positions_are_not_parsed_jats_coordinates(self):
        c,p=self.make('Wheat grows in soil.',kind='title');p['upstream_locator']['type']='wiki_parsed_prose'
        self.assertEqual(disposition(c,p,'original_evidence')['disposition'],'short_sentence_shape_not_a_quality_failure')
