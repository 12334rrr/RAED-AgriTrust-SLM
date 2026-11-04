import unittest
import json
from pathlib import Path
from unittest.mock import patch
from raed_agritrust.paragraph_definition_scope import reasons
from raed_agritrust.training_data import TrainingData

class ParagraphDefinitionScopeTests(unittest.TestCase):
 def q(self,s,title='Crop research'):return dict(subject=s,source_attribution=dict(title=title))
 def test_pronoun_clause_and_adverb_subjects_are_not_terms(self):
  for s in ['The latter','Heterosis or hybrid vigor is a phenomenon which','Alpha is the index that','The seedling stage primarily','The n']:
   self.assertTrue(reasons(self.q(s)),s)
 def test_acronyms_must_have_expansions_in_subject(self):
  for s in ['DS','The response of BMPs','BV of any individual','Stem DW']:
   self.assertIn('unexpanded_subject_acronym',reasons(self.q(s)))
  self.assertEqual(reasons(self.q('Peak viscosity (PV)')),[])
 def test_human_health_interface_is_quarantined(self):
  self.assertIn('human_health_or_psychological_source_scope',reasons(self.q('Psychological identification','Mental health of migrated agricultural population')))
 def test_scoped_agricultural_definition_is_preserved(self):
  for s in ['Heterosis','The fertilizer use efficiency (FUE)','Compost maturity','Cold tolerance']:
   self.assertEqual(reasons(self.q(s)),[])
 def test_prepublication_and_unknown_protocols_cannot_bypass_scope(self):
  class Frozen:
   def __init__(self,extension):self.extension=extension
   def read_text(self):return json.dumps(dict(schema_version='source-bound-training-v1',extension=self.extension))
  for extension in [dict(schema_version='paragraph-definition-training-v1'),dict(schema_version='unknown-v1'),'invalid']:
   with patch.object(TrainingData,'frozen',return_value=Frozen(extension)):
    with self.assertRaisesRegex(ValueError,'require scope refinement'):TrainingData(Path('.'),dict(path='candidate/manifest.json'))

if __name__=='__main__':unittest.main()
