import unittest
from raed_agritrust.data_pipeline.contract import text_hash,validate_chunk
from raed_agritrust.data_pipeline.quality import QualityRules
from raed_agritrust.data_pipeline.wiki_prose_chunks import project
from tests import test_wiki_prose_scope as scope_fixtures


class WikiProseChunkTests(unittest.TestCase):
    def setup_row(self,text):
        row=scope_fixtures.WikiProseScopeTests().row(text,[(text,text,[])])
        row.update(doc_id='doc',source_id='wiki',source_hash='hash',source_family='family',split='train',split_group_id='group',title='Wheat',parent_record_id='original')
        return row
    def rules(self):
        return QualityRules(dict(strong_zh_terms=['小麦'],strong_en_patterns=['wheat'],context_zh_terms=['土壤'],context_en_patterns=['soil'],validated_languages=['en','zh'],min_chars=25,min_context_terms=2))
    def cfg(self):return dict(target_chars=100,soft_max_chars=160,overlap_paragraphs=0,additional_risk_pattern=r'\bpesticides?\b')

    def test_packs_have_exact_source_spans_ids_and_no_overlap(self):
        row=self.setup_row('Wheat grows in suitable soil.\n\nWheat is grown on many farms.\n\nWheat requires suitable conditions.')
        output=project(row,self.rules(),self.cfg());self.assertEqual(len(output['chunks']),1)
        chunk=output['chunks'][0];validate_chunk(chunk,dict(doc_id='doc',content=dict(text=row['parsed']['text']),split='train'))
        self.assertEqual(chunk['wiki_prose_basis']['overlap_paragraphs'],0);self.assertTrue(chunk['purpose_review_pending'])

    def test_reference_sections_and_lists_are_not_prose_chunks(self):
        row=self.setup_row('Wheat grows in suitable soil.\n\n## References\n\nWheat bibliography is cited here.\n\n## Cultivation\n\n* Wheat is a crop with many uses.')
        result=project(row,self.rules(),self.cfg());self.assertEqual(len(result['chunks']),1)
        self.assertNotIn('bibliography',result['chunks'][0]['text']);self.assertNotIn('* Wheat',result['chunks'][0]['text'])

    def test_observed_chinese_bibliography_variants_are_not_prose(self):
        for title in ['參考','參考來源','書目','著作與論文','進一步閱讀']:
            row=self.setup_row('Wheat grows in suitable soil.\n\n## '+title+'\n\nWheat bibliography is cited here.\n\n## 栽培\n\nWheat irrigation affects crop growth.')
            with self.subTest(title=title):
                chunks=project(row,self.rules(),self.cfg())['chunks']
                self.assertEqual(len(chunks),2)
                self.assertFalse(any('bibliography' in c['text'] for c in chunks))

    def test_additional_plural_risk_does_not_bypass_parent_gate(self):
        row=self.setup_row('Wheat grows in suitable soil.\n\nPesticides are mentioned in the source.')
        self.assertEqual(project(row,self.rules(),self.cfg())['chunks'],[])

    def test_unrelated_paragraph_packs_keep_topic_rejection(self):
        row=self.setup_row('The company founder was born in this city and moved abroad.')
        chunk=project(row,self.rules(),self.cfg())['chunks'][0]
        self.assertEqual(chunk['projection_quality']['terminal_state'],'rejected_content')

    def test_oversize_paragraph_is_never_hard_cut(self):
        text='Wheat grows in suitable soil. '+('Very long indivisible evidence text '*20)
        row=self.setup_row(text);result=project(row,self.rules(),self.cfg())['chunks']
        self.assertEqual(len(result),1);self.assertEqual(result[0]['text'],text);self.assertTrue(result[0]['oversize'])

    def test_configuration_cannot_add_overlap(self):
        row=self.setup_row('Wheat grows in suitable soil.');cfg=self.cfg();cfg['overlap_paragraphs']=1
        with self.assertRaises(ValueError):project(row,self.rules(),cfg)

    def test_nonterminal_available_paragraph_is_not_quality_approved(self):
        row=self.setup_row('Wheat growth depends on several important conditions')
        result=project(row,self.rules(),self.cfg())['chunks'][0]
        self.assertEqual(result['projection_quality']['terminal_state'],'needs_review')
