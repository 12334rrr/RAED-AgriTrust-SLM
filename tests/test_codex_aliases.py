from copy import deepcopy
import unittest

from raed_agritrust.codex_aliases import normalize_ids
from raed_agritrust.pesticide_row_quotes import locate_quote


class AliasTests(unittest.TestCase):
    def test_aliases_preserve_identity_when_reordered(self):
        raw={'items':[{'id':'r001','reason':'second'},{'id':'r000','reason':'first'}]}
        before=deepcopy(raw)
        self.assertEqual(normalize_ids(raw,{'r000':'long-first','r001':'long-second'})['items'][0]['id'],'long-second')
        self.assertEqual(raw,before)

    def test_missing_duplicate_and_unknown_alias_fail(self):
        for ids in ([],['r000','r000'],['r000','r999']):
            with self.subTest(ids=ids),self.assertRaises(ValueError):
                normalize_ids({'items':[{'id':i}for i in ids]},{'r000':'one','r001':'two'})


class RowQuoteTests(unittest.TestCase):
    def setUp(self):
        self.text='Dose\nWheat    2     3\nBarley   9     9\n'
        self.row={'text':self.text,'selected_row':{'start':5,'end':22,
          'row_quote':self.text[5:22],'header_spans':[{'start':0,'end':4,'quote':'Dose'}]}}

    def test_cross_cell_quote_has_exact_parent_coordinates(self):
        quote='2     3';span=locate_quote(self.row,quote)
        self.assertEqual(self.text[span['start']:span['end']],quote)

    def test_other_crop_whitespace_rewrite_and_empty_fail(self):
        for quote in ('9     9','2 3','', '   '):
            with self.subTest(quote=quote),self.assertRaises(ValueError):locate_quote(self.row,quote)

    def test_changed_row_or_header_fails(self):
        for field in ('row','header'):
            r=deepcopy(self.row)
            if field=='row':r['selected_row']['row_quote']='changed'
            else:r['selected_row']['header_spans'][0]['quote']='changed'
            with self.subTest(field=field),self.assertRaises(ValueError):locate_quote(r,'2')


if __name__=='__main__':unittest.main()
