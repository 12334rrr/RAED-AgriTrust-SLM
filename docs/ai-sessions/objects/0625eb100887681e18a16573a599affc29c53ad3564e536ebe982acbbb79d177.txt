import unittest

from raed_agritrust.data_pipeline.reading_units import units


class ReadingUnitsTests(unittest.TestCase):
    def assert_lossless(self, text):
        rows = list(units(text))
        self.assertEqual(''.join(r['text'] for r in rows), text)
        cursor = 0
        for row in rows:
            self.assertEqual(row['start'], cursor)
            self.assertEqual(text[row['start']:row['end']], row['text'])
            cursor = row['end']
        self.assertEqual(cursor, len(text))
        return rows

    def test_unicode_quotes_newlines_and_unfinished_tail_are_not_dropped(self):
        text = '\n农业🌱有效。\nDo not apply. “Keep units.” Next!\n\nUnfinished at various\n'
        rows = self.assert_lossless(text)
        self.assertGreater(len(rows), 4)
        self.assertEqual(rows[-1]['boundary'], 'end_of_available_text')
        self.assertTrue(rows[-1]['text'].endswith('various\n'))

    def test_decimals_abbreviations_and_single_layout_newlines_stay_together(self):
        text = 'Dr. Smith used 2.5 mg/L, e.g. Water. Next line\ncontinues here. End.'
        rows = self.assert_lossless(text)
        self.assertEqual(rows[0]['text'], 'Dr. Smith used 2.5 mg/L, e.g. Water. ')
        self.assertIn('line\ncontinues', rows[1]['text'])

    def test_long_indivisible_prose_and_blank_text_are_preserved(self):
        for text in ['', ' \n\n ', 'x' * 50000, 'Sentence. ' * 1200]:
            self.assert_lossless(text)
        self.assertEqual(len(list(units('x' * 50000))), 1)

    def test_trailing_reference_markers_stay_with_the_preceding_sentence(self):
        rows=self.assert_lossless('农业有效。[参考1][参考2]下一句。 Water helps.[参考3] Next sentence.')
        self.assertEqual(rows[0]['text'],'农业有效。[参考1][参考2]')
        self.assertEqual(rows[2]['text'],'Water helps.[参考3] ')


if __name__ == '__main__':
    unittest.main()
