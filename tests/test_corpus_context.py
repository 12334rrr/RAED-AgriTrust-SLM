import unittest
from raed_agritrust.auto_release.corpus_context import merge
from raed_agritrust.data_pipeline.contract import text_hash


def row(a,b,text,cid):return dict(char_start=a,char_end=b,text=text,text_sha256=text_hash(text),chunk_id=cid)


class ContextMergeTests(unittest.TestCase):
    def test_overlap_merged_without_duplicate_text_or_lost_tail(self):
        s,ids=merge([row(0,6,'abcdef','a'),row(4,10,'efghij','b')])
        self.assertEqual(s,[dict(start=0,end=10,text='abcdefghij')]);self.assertEqual(ids,['a','b'])

    def test_gap_remains_explicit_and_is_not_invented(self):
        s,_=merge([row(0,3,'abc','a'),row(6,9,'ghi','b')]);self.assertEqual(len(s),2)
        self.assertEqual((s[0]['end'],s[1]['start']),(3,6))

    def test_different_overlap_fails(self):
        with self.assertRaises(ValueError):merge([row(0,6,'abcdef','a'),row(4,10,'XXghij','b')])


if __name__=='__main__':unittest.main()
