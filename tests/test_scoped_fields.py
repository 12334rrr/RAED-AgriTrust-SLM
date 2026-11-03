import unittest
from copy import deepcopy
from raed_agritrust.scoped_fields import original_span,annotate_scopes
from raed_agritrust.data_pipeline.contract import text_hash
from raed_agritrust.language_reconciliation import mask_wiki_markers

class ScopedTests(unittest.TestCase):
 def make(self,text,start=50):
  chunk=dict(chunk_id='c',text=text,char_start=start,doc_version='d',source_family='family',split='train')
  review=dict(chunk_id='c',text_sha256=text_hash(text),status='field_languages_recorded',segments=[dict(chunk_span=[0,len(text)],text_sha256=text_hash(text),language_from_compatible_source_tag='en',field='abstract')])
  return chunk,review
 def test_raw_and_normalized_coordinates_distinct_and_replayed(self):
  c,r=self.make('ﬁrst: Ｍａｉｚｅ under rainfed conditions in Kenya during ２０１９.')
  got=annotate_scopes(c,r);crop=got['scopes'][0]['fields']['crop']['evidence'][0]
  a,b=crop['chunk_span'];self.assertEqual(crop['raw_surface'],c['text'][a:b]);self.assertEqual(crop['raw_surface'],'Ｍａｉｚｅ');self.assertEqual(crop['value'],'maize')
  self.assertEqual(crop['parent_span'],[50+a,50+b]);self.assertEqual(got['scopes'][0]['year_mentions'][0]['relation'],'stated_year_not_validity')
  self.assertFalse(got['formal_R1'])
 def test_partial_ligature_cannot_invent_original_span(self):
  self.assertIsNone(original_span('ﬁ','ﬁ',0,1));self.assertEqual(original_span('ﬁ','ﬁ',0,2),(0,1))
  self.assertEqual(original_span('e\u0301','e\u0301',0,1),(0,2))
 def test_cyrillic_title_not_used_as_english_evidence(self):
  title='Исследование урожая';body='Maize under rainfed conditions.';c,r=self.make(title+'\n\n'+body)
  a=len(title)+2;r['segments'][0].update(chunk_span=[a,len(c['text'])],text_sha256=text_hash(body))
  got=annotate_scopes(c,r);e=got['scopes'][0]['fields']['crop']['evidence'][0];self.assertGreaterEqual(e['chunk_span'][0],a)
 def test_parser_marker_cannot_supply_crop_or_region(self):
  c,r=self.make('[未展开模板：Maize in Kenya] Wheat under irrigation in France.[参考1]')
  clean,markers=mask_wiki_markers(c['text']);r.update(status='wiki_parser_marker_reconciled',resolved_language='en',cleaned_text_sha256=text_hash(clean),ignored_parser_markers=markers)
  got=annotate_scopes(c,r)['scopes'][0]['fields'];self.assertEqual(got['crop']['values'],['wheat']);self.assertNotIn('KE',got['region']['values'])
 def test_missing_or_unsupported_scope_not_guessed(self):
  c,r=self.make('Maize under rainfed conditions.');r['segments'][0]['language_from_compatible_source_tag']=None
  self.assertEqual(annotate_scopes(c,r)['status'],'no_supported_scope')
 def test_mutation_or_forged_range_fails(self):
  c,r=self.make('Maize under rainfed conditions.');bad=deepcopy(r);bad['segments'][0]['chunk_span']=[-1,5]
  with self.assertRaises(ValueError):annotate_scopes(c,bad)
  bad=deepcopy(c);bad['text']='changed'
  with self.assertRaises(ValueError):annotate_scopes(bad,r)
