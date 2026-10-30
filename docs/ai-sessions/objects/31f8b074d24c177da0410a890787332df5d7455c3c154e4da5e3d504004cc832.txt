import unittest
from raed_agritrust.data_pipeline.contract import text_hash
from raed_agritrust.data_pipeline.wiki_prose_scope import paragraphs


class WikiProseScopeTests(unittest.TestCase):
    def row(self, source, pieces):
        segments=[];offset=0
        for raw,text,issues in pieces:
            segments.append(dict(source_start=offset,source_end=offset+len(raw),source_sha256=text_hash(raw),text=text,issues=issues,node_kind='fixture'))
            offset+=len(raw)
        text=''.join(p[1]for p in pieces)
        return dict(record_id='record',source_text=source,parent_doc_version=text_hash(source),language='en',
            source_attribution=dict(canonical_url='https://en.wikipedia.org/w/index.php?curid=1',page_id='1',revision_url='https://en.wikipedia.org/w/index.php?oldid=2',revision_id='2'),
            parsed=dict(text=text,text_sha256=text_hash(text),segments=segments,templates=[]),
            original_quality=dict(terminal_state='content_candidate',rule_signals=dict(high_risk=False)),rights=dict(purposes=dict(index=dict(eligible=False))))

    def test_inline_link_nodes_are_one_paragraph_without_permission_change(self):
        source='Wheat grows in [[soil]] with enough water.'
        row=self.row(source,[('Wheat grows in ','Wheat grows in ',[]),('[[soil]]','soil',[]),(' with enough water.',' with enough water.',[])])
        result=list(paragraphs(row));self.assertEqual(len(result),1);self.assertTrue(result[0]['shape_candidate'])
        self.assertFalse(result[0]['index_permission_unchanged']);self.assertEqual(len(result[0]['source_nodes']),3)

    def test_empty_removed_media_taints_its_surrounding_paragraph(self):
        source='Wheat cultivation has several stages.[[File:a]]'
        row=self.row(source,[(source[:-10],source[:-10],[]),('[[File:a]]','',['media_or_category_omitted'])])
        self.assertIn('parser_issue:media_or_category_omitted',list(paragraphs(row))[0]['scope_codes'])

    def test_unresolved_template_does_not_join_separate_plain_paragraph(self):
        source='{{Info}}\n\nWheat cultivation has several stages.'
        row=self.row(source,[('{{Info}}','[unresolved]',['unexpanded_template']),('\n\nWheat cultivation has several stages.','\n\nWheat cultivation has several stages.',[])])
        result=list(paragraphs(row));self.assertFalse(result[0]['shape_candidate']);self.assertTrue(result[1]['shape_candidate'])

    def test_literal_quote_or_page_notice_blocks_shape_review(self):
        source='The report says “wheat grows in suitable soil”.';row=self.row(source,[(source,source,[])])
        self.assertFalse(list(paragraphs(row))[0]['shape_candidate'])
        source='Wheat cultivation has several stages.';row=self.row(source,[(source,source,[])]);row['parsed']['templates']=[dict(name='Copyright attribution')]
        self.assertFalse(list(paragraphs(row))[0]['shape_candidate'])

    def test_original_high_risk_parent_is_not_reclassified(self):
        source='Wheat cultivation has several stages.';row=self.row(source,[(source,source,[])]);row['original_quality']['rule_signals']['high_risk']=True
        result=list(paragraphs(row))[0];self.assertTrue(result['shape_candidate']);self.assertFalse(result['parent_quality_candidate'])

    def test_ascii_quote_signal_does_not_reject_word_internal_apostrophe(self):
        for source in ["The field contains 'quoted evidence' about wheat.","'Wheat growth has several conditions."]:
            row=self.row(source,[(source,source,[])]);self.assertFalse(list(paragraphs(row))[0]['shape_candidate'])
        source="The farmer's wheat crop grows in suitable soil.";row=self.row(source,[(source,source,[])])
        self.assertTrue(list(paragraphs(row))[0]['shape_candidate'])

    def test_hash_gap_and_false_revision_url_fail_closed(self):
        source='Wheat cultivation has several stages.';row=self.row(source,[(source,source,[])])
        row['parsed']['segments'][0]['source_start']=1
        with self.assertRaises(ValueError):list(paragraphs(row))
        row=self.row(source,[(source,source,[])]);row['source_attribution']['revision_url']='https://evil.invalid/w/index.php?oldid=2'
        self.assertFalse(list(paragraphs(row))[0]['shape_candidate'])
        with self.assertRaises(ValueError):list(paragraphs(row,min_chars=1))

    def test_residual_wiki_markup_is_reviewed_without_rewriting_source(self):
        for source in ['Wheat grows -{zh:水稻;en:rice}- in suitable soil.',
                       'Wheat crops need [[water]] and suitable soil.',
                       'Wheat crops need <em>water</em> and suitable soil.']:
            row=self.row(source,[(source,source,[])])
            self.assertIn('residual_wiki_markup_requires_review',list(paragraphs(row))[0]['scope_codes'])
            self.assertEqual(row['parsed']['text'],source)

    def test_unclosed_quote_context_keeps_later_paragraphs_under_review(self):
        source='<blockquote>Quoted wheat cultivation evidence.\n\nA later paragraph has wheat and soil information.'
        row=self.row(source,[(source,source,[])])
        result=list(paragraphs(row));self.assertEqual(len(result),2)
        for item in result:
            self.assertIn('unresolved_html_quotation_context_requires_review',item['scope_codes'])
            self.assertFalse(item['shape_candidate'])
