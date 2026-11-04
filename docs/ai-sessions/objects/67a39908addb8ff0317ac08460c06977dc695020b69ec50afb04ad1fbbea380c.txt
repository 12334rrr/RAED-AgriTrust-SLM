"""A real definition relation passes; source similarity and permissions do not."""
from copy import deepcopy
import unittest
from raed_agritrust.source_bound_training import definition,sample,check_sample,VERSION


class SourceBoundTrainingTests(unittest.TestCase):
    def setUp(self):
        self.answer='The rhizosphere is a dynamic zone of biological activity surrounding plant roots.'
        self.row=dict(chunk_id='old',record_id='r',doc_id='d',doc_version='version',source_hash='raw',source_id='s',source_family='family',split='train',language='en',license='CC-BY-4.0',char_start=500,upstream_locator=dict(path='raw'),text=self.answer+' Another full source sentence.',source_attribution=dict(title='Fixture wheat study',authors=['Fixture Author'],license_url='https://creativecommons.org/licenses/by/4.0/',source_url='https://example.org/fixture'))
        self.cfg=dict(min_definition_chars=40,max_definition_chars=400,support_scope='Definition in supplied source')
        self.spec=dict(subject='The rhizosphere',start=0,end=len(self.answer))
        self.permission=dict(decision_ref='real-bound-fixture',purposes={p:dict(eligible=p in ('index','train'))for p in ('index','train','external_teacher')})

    def test_actual_quotation_produces_nonempty_messages_and_three_verdicts(self):
        c,q,msg=sample(self.row,self.spec,self.cfg,self.permission)
        self.assertEqual(c['text'],self.answer);self.assertEqual(c['char_start'],500)
        self.assertEqual([m['role']for m in msg['messages']],['system','user','assistant'])
        self.assertIn(self.answer,msg['messages'][2]['content'])
        self.assertTrue(all(x['passed']for x in q['three_filter_verdicts'].values()))
        self.assertFalse(msg['teacher_distillation']);self.assertFalse(q['auto_release']['human_review_performed'])
        self.assertFalse(q['auto_release']['rights']['purposes']['external_teacher']['eligible'])

    def test_keyword_match_and_cropped_or_negated_definition_do_not_pass(self):
        s=deepcopy(self.spec);s['start']=4
        with self.assertRaises(ValueError):definition(self.row,s,self.cfg)
        row=deepcopy(self.row);row['text']='In some papers '+row['text'];s=dict(self.spec,start=15,end=15+len(self.answer))
        with self.assertRaisesRegex(ValueError,'inside a sentence'):definition(row,s,self.cfg)
        row['text']=self.answer.replace('is a','is not a');s=dict(self.spec,end=len(row['text']))
        with self.assertRaises(ValueError):definition(row,s,self.cfg)

    def test_unknown_training_or_heldout_split_cannot_create_training_sample(self):
        rights=deepcopy(self.permission);rights['purposes']['train']['eligible']=False
        with self.assertRaisesRegex(ValueError,'purpose'):sample(self.row,self.spec,self.cfg,rights)
        c,q,_=sample(self.row,self.spec,self.cfg,self.permission);q['split']='test'
        with self.assertRaisesRegex(ValueError,'split'):check_sample(q,c,self.row,self.cfg)

    def test_changed_question_or_supported_quote_rejects(self):
        c,q,_=sample(self.row,self.spec,self.cfg,self.permission)
        q['answer']=q['answer'].replace('plant roots','plant leaves')
        with self.assertRaisesRegex(ValueError,'complete definition'):check_sample(q,c,self.row,self.cfg)
        c,q,_=sample(self.row,self.spec,self.cfg,self.permission);q['question']='What is the best fertilizer dose?'
        with self.assertRaisesRegex(ValueError,'question relation'):check_sample(q,c,self.row,self.cfg)

    def test_context_risk_or_false_human_identity_refuses(self):
        row=deepcopy(self.row);row['text']+=' An insecticide was applied.'
        with self.assertRaisesRegex(ValueError,'unsafe'):sample(row,self.spec,self.cfg,self.permission)
        c,q,_=sample(self.row,self.spec,self.cfg,self.permission);q['auto_release']['expert_verified']=True
        with self.assertRaisesRegex(ValueError,'identity'):check_sample(q,c,self.row,self.cfg)

    def test_parent_offsets_are_original_not_normalized_or_relative(self):
        c,q,_=sample(self.row,self.spec,self.cfg,self.permission)
        q['citation']['original_parent_span']=[0,len(self.answer)]
        with self.assertRaisesRegex(ValueError,'coordinate'):check_sample(q,c,self.row,self.cfg)


if __name__=='__main__':unittest.main()
