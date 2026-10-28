from copy import deepcopy
import unittest
from raed_agritrust.auto_release.approved_boundaries import resegment,audit_group
from raed_agritrust.data_pipeline.contract import digest,text_hash


def rows_for(text,spans):
    return [dict(record_id='r',doc_id='d',doc_version=text_hash(text),text=text[a:b],text_sha256=text_hash(text[a:b]),
                 char_start=a,char_end=b,chunk_id=digest([a,b]),quality_decision_ref='q',
                 rights_decision_ref='metadata-only',split='test')for a,b in spans]


class ApprovedBoundaryTests(unittest.TestCase):
    def test_full_coverage_retains_short_abstract_and_source_characters(self):
        text='Title\n\n'+('The crops grew well at various \nconcentrations. '*25)
        old=rows_for(text,[(0,650),(600,len(text))]);new,decision=resegment(old,text)
        audit_group(old,new,text,decision)
        self.assertEqual(''.join(r['text']for r in new),text)
        self.assertFalse(decision['removed_spans'])

    def test_partial_coverage_drops_dangling_sentence_without_extending_permission(self):
        text=('The soil retains water for the crops. '*12)+'The oils were tested at various concentrations. Other content.'
        end=text.index('concentrations');old=rows_for(text,[(0,end)])
        new,decision=resegment(old,text);audit_group(old,new,text,decision)
        self.assertEqual(decision['removed_spans'][-1]['reason'],'trailing_incomplete_sentence')
        self.assertNotIn('various',new[-1]['text'])
        changed=deepcopy(new);changed[-1]['rights_decision_ref']='expanded'
        with self.assertRaises(ValueError):audit_group(old,changed,text,decision)

    def test_missing_middle_is_not_filled_and_exclusion_is_accounted(self):
        text='A long complete sentence about crops and soil. '*50
        old=rows_for(text,[(5,800),(1200,len(text))]);new,decision=resegment(old,text)
        audit_group(old,new,text,decision)
        self.assertTrue(all(not(r['char_start']<1200 and r['char_end']>800)for r in new))
        bad=deepcopy(decision);bad['removed_spans']=[]
        with self.assertRaises(ValueError):audit_group(old,new,text,bad)

    def test_oversize_sentence_quarantines_source_span_with_reason(self):
        text='x '*1500;old=rows_for(text,[(0,len(text))]);new,decision=resegment(old,text)
        self.assertFalse(new);self.assertEqual(decision['removed_spans'][0]['reason'],'oversize_indivisible_sentence')
        audit_group(old,new,text,decision)


if __name__=='__main__':unittest.main()
