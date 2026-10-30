import unittest

from raed_agritrust.data_pipeline.context_boundaries import coverage


class ContextBoundaryTests(unittest.TestCase):
    def test_overlap_and_adjacent_spans_conserve_source(self):
        result = coverage('abcdef', [(3, 6), (0, 4)])
        self.assertEqual(result['source_spans'], [[0, 6]])
        self.assertEqual(result['covered_chars'], 6)
        self.assertEqual(result['overlap_chars'], 1)
        self.assertTrue(result['complete_archived_parent'])

    def test_gap_cannot_be_hidden_by_total_overlapping_lengths(self):
        result = coverage('ab cde fg', [(0, 2), (0, 2), (4, 9)])
        self.assertEqual(result['gaps'], [[2, 4]])
        self.assertEqual(result['missing_nonwhitespace_chars'], 1)
        self.assertFalse(result['all_nonwhitespace_covered'])

    def test_whitespace_is_still_a_visible_gap(self):
        result = coverage('one\n\ntwo', [(0, 3), (5, 8)])
        self.assertFalse(result['complete_archived_parent'])
        self.assertTrue(result['all_nonwhitespace_covered'])
        self.assertEqual(result['missing_chars'], 2)

    def test_word_cut_is_distinct_from_sentence_boundary(self):
        result = coverage('A word. Next sentence.', [(0, 4), (8, 22)])
        self.assertEqual(result['end_inside_latin_word'], 1)
        self.assertEqual(result['start_inside_latin_word'], 0)
        self.assertEqual(result['end_inside_reading_unit'], 1)

    def test_single_layout_newline_is_not_a_sentence(self):
        result = coverage('Natural products\nwere examined.', [(0, 16)])
        self.assertEqual(result['end_inside_reading_unit'], 1)
        self.assertEqual(result['end_inside_latin_word'], 0)

    def test_cjk_boundaries_not_reported_as_latin_word_cuts(self):
        result = coverage('水稻生长。小麦生长。', [(0, 5), (5, 10)])
        self.assertEqual(result['start_inside_latin_word'], 0)
        self.assertEqual(result['end_inside_reading_unit'], 0)

    def test_invalid_coordinates_fail_closed(self):
        for span in [(-1, 1), (0, 4), (1, 1), (False, 2), (1.0, 2)]:
            with self.subTest(span=span), self.assertRaises(ValueError):
                coverage('abc', [span])

    def test_empty_selection_retains_entire_missing_parent(self):
        result = coverage('abc', [])
        self.assertEqual(result['gaps'], [[0, 3]])
        self.assertEqual(result['missing_nonwhitespace_chars'], 3)
