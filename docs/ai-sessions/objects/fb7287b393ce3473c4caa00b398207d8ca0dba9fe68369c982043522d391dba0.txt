import unittest
import xml.etree.ElementTree as ET

from raed_agritrust.data_pipeline.jats_scope import excluded_blocks, overlaps


class JatsScopeTests(unittest.TestCase):
    def check(self, inner, text):
        root = ET.fromstring('<article><body><p>'+inner+'</p></body></article>')
        return excluded_blocks(root, text, [dict(kind='p', xpath='/article/body/p[1]',
                                                char_start=0, char_end=len(text))])

    def test_nested_table_excludes_whole_flattened_paragraph(self):
        result = self.check('Prose<table-wrap><table><tr><td>123</td></tr></table></table-wrap>end', 'Prose123end')
        self.assertEqual(result[0]['excluded_descendant_tags'], ['table', 'table-wrap'])
        self.assertTrue(overlaps(result, 0, 5))
        self.assertFalse(overlaps(result, 11, 12))

    def test_inline_format_and_citation_are_narrative(self):
        self.assertEqual(self.check('<italic>Wheat</italic> grows<xref>1</xref>.', 'Wheat grows1.'), [])

    def test_inline_graphic_also_requires_scope_exclusion(self):
        self.assertEqual(self.check('A<inline-formula><graphic/></inline-formula>B', 'AB')[0]['excluded_descendant_tags'], ['graphic'])

    def test_unrelated_sibling_table_does_not_exclude_narrative(self):
        root = ET.fromstring('<article><body><p>Wheat.</p><table-wrap><table/></table-wrap></body></article>')
        self.assertEqual(excluded_blocks(root, 'Wheat.', [dict(kind='p', xpath='/article/body/p[1]', char_start=0, char_end=6)]), [])

    def test_source_drift_or_wrong_path_fails_closed(self):
        with self.assertRaises(ValueError):
            self.check('Changed', 'Original')
        root = ET.fromstring('<article><body><p>Original</p></body></article>')
        for path in ['/article/body/p[2]', '/article/../p', './/p']:
            with self.subTest(path=path), self.assertRaises(ValueError):
                excluded_blocks(root, 'Original', [dict(kind='p', xpath=path, char_start=0, char_end=8)])
