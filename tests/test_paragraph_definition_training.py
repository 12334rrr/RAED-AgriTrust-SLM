import unittest
from pathlib import Path
from raed_agritrust.paragraph_definition_training import specifications,decision,subject_key,Replay
from raed_agritrust.paragraph_cpt import Heldout
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.source_bound_training import sample

CFG=dict(min_definition_chars=40,max_definition_chars=400,support_scope='Exact definition in supplied source')
OVERLAP=dict(word_ngram=5,normalized_containment_min_chars=40,jaccard_threshold=.6)
TEXT='Heterosis refers to the improved performance of hybrids relative to their parents.'

class ParagraphDefinitionsTests(unittest.TestCase):
 def row(self,text=TEXT):return dict(text=text,language='en')
 def spec(self,text=TEXT):return list(specifications(text))[0][0]
 def test_only_explicit_relations_and_exact_unicode_offsets(self):
  text='A prior observation concerns naïve samples. '+TEXT+' Additional context follows.'
  specs=list(specifications(text));self.assertEqual(len(specs),1);spec,bad=specs[0];self.assertIsNone(bad)
  self.assertEqual(text[spec['start']:spec['end']],TEXT)
  answer,_,_=decision(self.row(text),spec,CFG,Heldout([],OVERLAP),set(),set(),set());self.assertEqual(answer,TEXT)
  self.assertEqual(list(specifications('Heterosis is an important biological phenomenon.')),[])
 def test_anaphoric_subject_is_quarantined(self):
  for subject in ('This','These plants','The present study'):
   self.assertEqual(list(specifications(TEXT.replace('Heterosis',subject)))[0][1],'unresolved_subject')
 def test_conditions_are_rejected_without_trimming(self):
  for text in (TEXT[:-1]+' but not under all conditions.',TEXT.replace('improved','20 percent improved'),TEXT.replace('improved','recommended improved')):
   with self.assertRaises(ValueError):decision(self.row(text),self.spec(text),CFG,Heldout([],OVERLAP),set(),set(),set())
 def test_heldout_answer_and_subject_are_excluded(self):
  heldout=Heldout([dict(sample_id='test',answer=TEXT)],OVERLAP)
  with self.assertRaisesRegex(ValueError,'heldout'):decision(self.row(),self.spec(),CFG,heldout,set(),set(),set())
  with self.assertRaisesRegex(ValueError,'heldout'):decision(self.row(),self.spec(),CFG,Heldout([],OVERLAP),{'heterosis'},set(),set())
 def test_existing_subject_canonicalisation_does_not_change_quoted_text(self):
  self.assertEqual(subject_key('The term Heterosis'),'heterosis')
  with self.assertRaisesRegex(ValueError,'duplicate_subject'):decision(self.row(),self.spec(),CFG,Heldout([],OVERLAP),set(),{'heterosis'},set())
  answer,_,_=decision(self.row(),self.spec(),CFG,Heldout([],OVERLAP),set(),set(),set());self.assertEqual(answer,TEXT)
 def test_unknown_training_permission_cannot_be_admitted(self):
  row=self.row();right=dict(purposes=dict(download='yes',index='yes',train='unknown'),human_review_performed=False);right['decision_id']=digest(right)
  class Source:
   def row(self,cid):return 'parent',row,right
  row['chunk_id']='cid';row['split']='train'
  with self.assertRaisesRegex(ValueError,'purpose'):Replay(Path('.'),Source(),{}).check(row)
 def test_template_does_not_invent_a_free_answer(self):
  r=dict(self.row(),chunk_id='p',doc_id='doc',doc_version='v',source_hash='hash',char_start=100,record_id='record',source_id='s',source_family='f',upstream_locator={'path':'source'},license='CC-BY-3.0',source_attribution=dict(source_url='https://example.org/source',title='Crop research',authors=['Author'],license_url='https://creativecommons.org/licenses/by/3.0/'))
  permission=dict(decision_ref='source#decision',purposes={p:dict(eligible=True)for p in ('index','train')})
  c,q,m=sample(r,self.spec(),CFG,permission)
  self.assertEqual(q['answer'],TEXT);self.assertEqual(c['text'],TEXT);self.assertEqual(q['citation']['original_parent_span'],[100,100+len(TEXT)])
  self.assertFalse(m['teacher_distillation']);self.assertTrue(m['messages'][-1]['content'].startswith(TEXT+'\n\nSource: '))

if __name__=='__main__':unittest.main()
