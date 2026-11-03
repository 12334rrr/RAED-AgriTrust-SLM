import unittest
from copy import deepcopy
from raed_agritrust.data_pipeline.wiki_plaintext import parse
from raed_agritrust.data_pipeline.wiki_sections import section_intervals, non_prose_overlaps, non_prose_title


class WikiSectionTests(unittest.TestCase):
    def test_reference_parent_taints_nested_sections_but_not_next_peer(self):
        source='Wheat is grown in soil.\n\n== 參考來源 ==\nA source.\n=== 書目 ===\nA cited book.\n== 栽培 ==\nWheat irrigation improves growth.'
        parsed=parse(source);intervals=section_intervals(parsed,source)
        start=parsed['text'].index('A cited book.')
        hits=non_prose_overlaps(dict(char_start=start,char_end=start+13),intervals)
        self.assertEqual(hits[0]['section_path'],['參考來源','書目'])
        self.assertEqual(hits[0]['blocked_titles'],['參考來源','書目'])
        start=parsed['text'].index('Wheat irrigation')
        self.assertEqual(non_prose_overlaps(dict(char_start=start,char_end=len(parsed['text'])),intervals),[])

    def test_all_observed_heading_variants_and_exact_matching(self):
        for title in ['參考','参考','書目','著作與論文','進一步閱讀','進一步閱讀  ','  SELECTED  PUBLICATIONS']:
            with self.subTest(title=title):self.assertTrue(non_prose_title(title))
        for title in ['Reference evapotranspiration','Publications about wheat physiology','研究方法','引用对照作物']:
            with self.subTest(title=title):self.assertFalse(non_prose_title(title))

    def test_literal_hash_text_is_not_a_heading_node(self):
        source='Wheat soil conditions.\n## References\nWheat should remain pending ordinary text.'
        parsed=parse(source);intervals=section_intervals(parsed,source)
        self.assertFalse(any(h['headings'] for h in intervals))

    def test_crossing_chunk_is_quarantined_as_whole_without_editing_text(self):
        source='Wheat soil conditions.\n== References ==\nA wheat bibliography citation.'
        parsed=parse(source);intervals=section_intervals(parsed,source)
        chunk=dict(char_start=0,char_end=len(parsed['text']))
        self.assertEqual(len(non_prose_overlaps(chunk,intervals)),1)

    def test_heading_leading_whitespace_does_not_taint_preceding_pack(self):
        source='Wheat soil conditions.\n\n== References ==\nA wheat bibliography citation.'
        parsed=parse(source);intervals=section_intervals(parsed,source)
        end=parsed['text'].index('## References')
        self.assertEqual(non_prose_overlaps(dict(char_start=0,char_end=end),intervals),[])

    def test_source_or_parsed_span_tampering_fails(self):
        source='Wheat grows in soil.\n== Sources ==\nCited wheat book.';parsed=parse(source)
        for field in ['source_sha256','source_start','text']:
            changed=deepcopy(parsed)
            if field=='source_start':changed['segments'][0][field]=1
            elif field=='text':changed['segments'][0][field]='altered'
            else:changed['segments'][0][field]='0'*64
            with self.subTest(field=field),self.assertRaises(ValueError):section_intervals(changed,source)

    def test_nested_html_container_heading_has_enclosing_source_scope(self):
        source='== Types ==\nWheat varieties.\n<div>\n== Nutrition ==\nWheat minerals.\n== References ==\nA wheat book.\n</div>'
        parsed=parse(source);intervals=section_intervals(parsed,source)
        start=parsed['text'].index('A wheat book.')
        hit=non_prose_overlaps(dict(char_start=start,char_end=start+13),intervals)[0]
        self.assertEqual(hit['section_path'],['References'])
        self.assertEqual(hit['headings'][0]['source_position_scope'],'enclosing_top_level_syntax_node')

    def test_reference_number_in_heading_keeps_full_page_identity(self):
        source='Wheat<ref>first</ref>.\n== 優點<ref>second</ref> ==\nWheat soil conditions.'
        parsed=parse(source);intervals=section_intervals(parsed,source)
        self.assertEqual(intervals[-1]['section_path'],['優點[参考2]'])
