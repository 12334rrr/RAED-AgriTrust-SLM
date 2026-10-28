"""Boundary regression fixtures, including PDF layout newline and decimals."""
from copy import deepcopy
import unittest

from raed_agritrust.auto_release.abstract_boundaries import complete_parent, ranges, repair
from raed_agritrust.data_pipeline.contract import digest, text_hash


def fixtures(text):
    common = dict(record_id='r', doc_id='d', doc_version=text_hash(text),
                  upstream_locator={'type': 'agris'}, license_scope='metadata only',
                  rights_decision_ref='rights', split='test', quality_decision_ref='q')
    cut = len(text) // 2
    return [dict(common, chunk_id=digest([a,b]), char_start=a, char_end=b,
                 text=text[a:b], text_sha256=text_hash(text[a:b]))
            for a,b in [(0,cut+4),(cut,len(text))]]


class AbstractBoundaryTests(unittest.TestCase):
    def test_layout_newline_does_not_cut_short_complete_abstract(self):
        text='Title\n\n'+('A complete sentence about crops. '*34)+'The oils were used at various \nconcentrations. The result was positive.'
        self.assertLess(len(text),2000)
        rows=repair(fixtures(text))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['text'],text)
        self.assertEqual(rows[0]['content_completeness'],'complete_title_and_abstract')
        self.assertEqual(rows[0]['rights_decision_ref'],'rights')
        self.assertEqual(rows[0]['split'],'test')
        self.assertNotIn(rows[0]['chunk_id'],rows[0]['boundary_repair']['original_chunk_ids'])

    def test_long_abstract_tiles_exactly_and_preserves_conditions_and_units(self):
        text=('At 2.5 mg/L the leaves grew at various \nconcentrations. '*90)
        spans=ranges(text)
        self.assertEqual(''.join(text[a:b]for a,b in spans),text)
        self.assertTrue(all(b-a<=2000 for a,b in spans))
        self.assertTrue(all('various'!=text[:b].rstrip().split()[-1] for a,b in spans))
        self.assertTrue(all(text[a:b].count('2.5')>0 for a,b in spans))

    def test_missing_coverage_overlap_change_or_rights_change_fail_closed(self):
        rows=fixtures('A complete source abstract. '*50)
        self.assertEqual(complete_parent(rows),'A complete source abstract. '*50)
        cases=[]
        gap=deepcopy(rows);gap[0]['char_end']=1;gap[0]['text']=gap[0]['text'][:1];gap[0]['text_sha256']=text_hash(gap[0]['text']);cases.append(gap)
        bad=deepcopy(rows);bad[1]['text']='X'+bad[1]['text'][1:];bad[1]['text_sha256']=text_hash(bad[1]['text']);cases.append(bad)
        bad=deepcopy(rows);bad[1]['rights_decision_ref']='changed';cases.append(bad)
        bad=deepcopy(rows);bad[0]['doc_version']='f'*64;cases.append(bad)
        for case in cases:
            with self.assertRaises(ValueError):complete_parent(case)

    def test_oversize_sentence_is_not_silently_truncated(self):
        text='x '*1200
        self.assertEqual(ranges(text),[(0,len(text))])
        with self.assertRaisesRegex(ValueError,'oversize'):repair(fixtures(text))


if __name__=='__main__':unittest.main()
