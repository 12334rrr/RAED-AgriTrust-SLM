import unittest
from raed_agritrust.model_qrels import validate_judgment,agreed_judgment


class ModelQrelsTests(unittest.TestCase):
    text='Rice roots were observed under the specified treatment.'

    def test_positive_requires_exact_support_and_coordinates(self):
        r=validate_judgment(self.text,dict(relevance=1,quote='Rice roots were observed',reason='partial'))
        self.assertEqual(self.text[r['start']:r['end']],r['quote'])
        for quote in ('Rice roots', 'rice roots were observed'):
            with self.assertRaises(ValueError):validate_judgment(self.text,dict(relevance=2,quote=quote))

    def test_zero_keeps_empty_quote_without_fabricated_position(self):
        r=validate_judgment(self.text,dict(relevance=0,quote=''))
        self.assertIsNone(r['start'])
        with self.assertRaises(ValueError):validate_judgment(self.text,dict(relevance=0,quote=self.text))

    def test_disagreement_stays_unjudged_and_not_negative(self):
        r=agreed_judgment(self.text,dict(relevance=0,quote=''),dict(relevance=1,quote=self.text))
        self.assertIsNone(r['relevance']);self.assertFalse(r['agreement']);self.assertFalse(r['formal_R2_eligible'])

    def test_boolean_is_not_integer_grade(self):
        with self.assertRaises(ValueError):validate_judgment(self.text,dict(relevance=True,quote=self.text))


if __name__=='__main__':unittest.main()
