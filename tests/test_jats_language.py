from copy import deepcopy
import unittest

from raed_agritrust.data_pipeline import jats
from raed_agritrust.data_pipeline.contract import text_hash
from raed_agritrust.jats_language import reconcile_jats, source_node
from raed_agritrust.scoped_fields import annotate_scopes
import xml.etree.ElementTree as ET


class JatsLanguageTests(unittest.TestCase):
    def make(self, body, lang='en'):
        attr = '' if lang is None else ' xml:lang="' + lang + '"'
        xml = '<article' + attr + '><front><article-meta><title-group><article-title>Crop trial</article-title></title-group></article-meta></front><body>' + body + '</body></article>'
        record = dict(original_xml=xml, ids={'pmc': '1'})
        content, metadata, kind, _ = jats.content(record)
        parent = dict(content=content, metadata=metadata, record_type=kind,
                      original_text_hash=text_hash(xml), upstream_locator={'type': 'jats_xml'})
        text = content['text']
        chunk = dict(chunk_id='c', text=text, char_start=0, char_end=len(text), doc_version=text_hash(text), source_family='f', split='train')
        return parent, chunk, record

    def supported(self, result, chunk):
        return [chunk['text'][s['chunk_span'][0]:s['chunk_span'][1]] for s in result['segments'] if s['language_from_compatible_source_tag']]

    def test_embedded_names_remain_raw_and_english_scope_is_usable(self):
        parent, chunk, record = self.make('<p>Wheat production in Oregon uses (Актинидия Ананасая) as a quoted cultivar name. Irrigation affects crop yield.</p>')
        result = reconcile_jats(parent, chunk, record)
        self.assertIsNone(result['resolved_language'])
        self.assertEqual(result['status'], 'jats_partial_field_scope_recorded')
        self.assertGreater(result['readable_tagged_chars'], 80)
        self.assertTrue(result['raw_reparse_verified'])
        self.assertFalse(result['formal_R1'])
        self.assertFalse(result['language_gold_verified'])
        self.assertFalse(any('Актинидия' in text for text in self.supported(result, chunk)))
        for segment in result['segments']:
            a, b = segment['parent_span']
            self.assertEqual(text_hash(parent['content']['text'][a:b]), segment['text_sha256'])
        result['text_sha256'] = text_hash(chunk['text'])
        fields = annotate_scopes(chunk, result)
        self.assertTrue(any('wheat' in s['fields']['crop']['values'] for s in fields['scopes']))

    def test_default_parser_english_is_not_an_explicit_declaration(self):
        parent, chunk, record = self.make('<p>Wheat production and irrigation conditions.</p>', lang=None)
        self.assertEqual(parent['metadata']['language'], 'en')
        result = reconcile_jats(parent, chunk, record)
        self.assertEqual(result['readable_tagged_chars'], 0)
        self.assertIsNone(result['resolved_language'])

    def test_inline_language_override_is_not_inherited_as_english(self):
        parent, chunk, record = self.make('<p>Wheat production: <italic xml:lang="fr">culture du blé</italic> is quoted.</p>')
        result = reconcile_jats(parent, chunk, record)
        scopes = self.supported(result, chunk)
        self.assertFalse(any('culture du' in text for text in scopes))
        self.assertTrue(any('nested_xml_language_change_requires_finer_mapping' in s['review_reasons'] for s in result['segments']))

    def test_scientific_symbol_not_replaced_or_promoted_to_language(self):
        parent, chunk, record = self.make('<p>The ФC31 integrase affects recombination efficiency in porcine embryos.</p>')
        result = reconcile_jats(parent, chunk, record)
        self.assertEqual(result['excluded_non_latin_tokens'][0]['surface'], 'ФC31')
        self.assertIn('ФC31', chunk['text'])
        self.assertFalse(any('ФC31' in text for text in self.supported(result, chunk)))

    def test_chunk_start_inside_mixed_script_token_does_not_create_latin_scope(self):
        parent, chunk, record = self.make('<p>The ФC31integrase affects wheat production and irrigation.</p>')
        start = chunk['text'].index('C31integrase')
        chunk.update(char_start=start, text=chunk['text'][start:])
        result = reconcile_jats(parent, chunk, record)
        self.assertEqual(result['excluded_non_latin_tokens'][0]['surface'], 'C31integrase')
        self.assertFalse(any('C31integrase' in text for text in self.supported(result, chunk)))

    def test_original_hash_and_metadata_tampering_fail(self):
        parent, chunk, record = self.make('<p>Wheat production under irrigation conditions.</p>')
        for key in ('original_text_hash', 'positions', 'language', 'content'):
            changed = deepcopy(parent)
            if key == 'positions':
                changed['metadata']['source_positions'][1]['char_start'] += 1
            elif key == 'language':
                changed['metadata']['language'] = 'zh'
            elif key == 'content':
                changed['content']['text'] += ' altered'
            else:
                changed[key] = '0'*64
            with self.subTest(key=key), self.assertRaises(ValueError):
                reconcile_jats(changed, chunk, record)

    def test_no_nfkc_offset_conversion(self):
        parent, chunk, record = self.make('<p>２０１９ wheat growth and irrigation (麻子仁) conditions.</p>')
        result = reconcile_jats(parent, chunk, record)
        hit = result['excluded_non_latin_tokens'][0]
        self.assertEqual(chunk['text'][slice(*hit['chunk_span'])], '(麻子仁)')
        self.assertEqual(hit['parent_span'][0], parent['content']['text'].index('(麻子仁)'))

    def test_ambiguous_missing_or_unsafe_xpath_fails(self):
        root = ET.fromstring('<article><body><p>one</p><p>two</p></body></article>')
        for xpath in ('/article/body/p', '/article/body/p[3]', '/article/body/../p[1]'):
            with self.subTest(xpath=xpath), self.assertRaises(ValueError):
                source_node(root, xpath)

    def test_tables_remain_pending_for_cell_level_language_mapping(self):
        parent, chunk, record = self.make('<table-wrap><table><tr><td>Wheat irrigation conditions</td></tr></table></table-wrap>')
        result = reconcile_jats(parent, chunk, record)
        self.assertFalse(any('Wheat irrigation' in text for text in self.supported(result, chunk)))


if __name__ == '__main__':
    unittest.main()
