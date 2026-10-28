"""Optional parser tests use the isolated pinned wiki runtime when supplied."""
import importlib.util
import unittest

from raed_agritrust.data_pipeline.wiki_plaintext import parse


@unittest.skipUnless(importlib.util.find_spec('mwparserfromhell'),'optional pinned wiki runtime absent')
class WikiPlaintextTests(unittest.TestCase):
    def test_full_prose_links_references_negation_and_decimal_are_retained(self):
        raw="== Soil ==\nDo not apply 2.5 mg/L to [[maize|corn]].<ref name='a'>[https://example.org Source]</ref>\n\nLast sentence."
        out=parse(raw)
        self.assertIn('Do not apply 2.5 mg/L to corn.',out['text'])
        self.assertTrue(out['text'].endswith('Last sentence.'))
        self.assertEqual(out['references'][0]['name'],'a')
        self.assertEqual(sum(s['source_end']-s['source_start']for s in out['segments']),len(raw))
        self.assertEqual(out['source_node_coverage'],1.0)

    def test_templates_are_explicit_not_silently_deleted_or_evaluated(self):
        out=parse('The yield is {{convert|10|kg|lb}}. {{#invoke:unsafe|main}} End.')
        self.assertEqual(len(out['templates']),2)
        self.assertIn('未展开模板',out['text'])
        self.assertEqual(out['templates'][0]['parameters'][0]['value'],'10')
        self.assertFalse(out['all_templates_expanded'])
        self.assertEqual(out['index_permission'],'unchanged_not_granted_by_parsing')

    def test_table_cells_and_spans_keep_units_and_merge_attributes(self):
        out=parse('{| class="wikitable"\n! Crop !! Area\n|-\n| Wheat || 2.5 ha\n|}')
        self.assertEqual(len(out['tables']),1)
        self.assertTrue(out['tables'][0]['complete_cell_structure'])
        self.assertIn('2.5 ha',str(out['tables'][0]['rows']))
        self.assertIn('结构化表格',out['text'])

    def test_scripts_quotes_and_superscripts_are_not_ordinary_approved_prose(self):
        out=parse('Area m<sup>2</sup> <script>send()</script><blockquote>quote</blockquote>')
        self.assertIn('m{sup:2}',out['text'])
        self.assertNotIn('send()',out['text'])
        issues={x for s in out['segments']for x in s['issues']}
        self.assertIn('active_content_quarantined',issues)
        self.assertIn('third_party_quotation',issues)

    def test_html_source_is_text_extracted_without_executing_media(self):
        out=parse('<p>Water &amp; <b>soil</b>.</p><iframe src="https://example.org/"/>')
        self.assertIn('Water & soil.',out['text'])
        self.assertIn('已隔离主动内容',out['text'])


if __name__=='__main__':unittest.main()
