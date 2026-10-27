from pathlib import Path
import json,tempfile,unittest
from unittest.mock import patch
from raed_agritrust.worldbank_document_catalog import harvest,parse_page
from raed_agritrust.acquisition import SCHEMA
from raed_agritrust.data_pipeline.contract import digest,file_hash

class DocumentCatalogTests(unittest.TestCase):
 def prepare(self,root):
  raw=root/'data/raw/seed.json';raw.parent.mkdir(parents=True);raw.write_text(json.dumps(dict(rows=1,os=0,total=2,documents={'D1':{'id':'1','display_title':'Synthetic catalogue entry'},'facets':{}})))
  spec=dict(object_id='catalogue',source_id='fixture',url='https://search.worldbank.org/api/v3/wds?format=json&qterm=agriculture&rows=1&os=0',path='data/raw/seed.json',format='json',max_bytes=10000,rights={'download':'yes','index':'unknown'},dataset='Synthetic catalogue')
  plan=dict(schema_version=SCHEMA,run_id='fixture-seed-page',objects=[spec],max_attempts=2);pp=root/'plan.json';pp.write_text(json.dumps(plan));sp=root/'state.json';sp.write_text(json.dumps(dict(status='snapshot_complete',plan_sha256=digest(plan),objects=[dict(state='downloaded_verified',spec=spec,sha256=file_hash(raw),bytes=raw.stat().st_size)])))
  cfg=root/'config.json';cfg.write_text(json.dumps(dict(seed_plan='plan.json',seed_plan_sha256=file_hash(pp),seed_status='state.json',seed_status_sha256=file_hash(sp),transport_sha256=file_hash(Path(__file__).resolve().parents[1]/'src/raed_agritrust/worldbank_documents.py'),max_pages=10,max_hours=1)));return cfg
 def worker(self,root,body,calls):
  class Fake:
   def __init__(self,unused,plan):self.plan=plan
   def run(self):
    spec=self.plan['objects'][0];calls.append(spec['url'])
    if body is None:return dict(status='partial',objects=[dict(state='blocked_access')])
    p=root/spec['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body);return dict(status='snapshot_complete',objects=[dict(state='downloaded_verified',sha256=file_hash(p))])
  return Fake
 def test_seed_is_not_downloaded_and_complete_pages_export_original_metadata(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);cfg=self.prepare(root);calls=[];body=json.dumps(dict(rows=1,os=1,total=2,documents={'D2':{'id':'2','display_title':'Synthetic item 2','unknown_field':'kept'}}))
   with patch('raed_agritrust.worldbank_document_catalog.WorldBankDocumentsCurlQueue',self.worker(root,body,calls)):result=harvest(root,cfg,'fixture-document-complete')
   self.assertEqual(len(calls),1);self.assertEqual(result['metadata_items'],2);self.assertEqual(result['formal_R1'],0)
   rows=[json.loads(s)for s in(root/result['metadata_path']).read_text().splitlines()];self.assertEqual(rows[1]['provider_record']['unknown_field'],'kept')
 def test_denial_does_not_export_partial_catalogue_or_restart_seed(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);cfg=self.prepare(root);calls=[]
   with patch('raed_agritrust.worldbank_document_catalog.WorldBankDocumentsCurlQueue',self.worker(root,None,calls)):result=harvest(root,cfg,'fixture-document-denied')
   self.assertIsNone(result);self.assertEqual(len(calls),1);self.assertFalse((root/'data/manifests/fixture-document-denied/consumption.json').exists())
 def test_changed_total_duplicate_key_and_truncated_page_fail_coverage(self):
  for body in (dict(rows=1,os=1,total=3,documents={'D2':{'id':'2'}}),dict(rows=1,os=1,total=2,documents={'D1':{'id':'1'}}),dict(rows=1,os=1,total=2,documents={})):
   with self.subTest(),tempfile.TemporaryDirectory()as d:
    root=Path(d);cfg=self.prepare(root);calls=[]
    with patch('raed_agritrust.worldbank_document_catalog.WorldBankDocumentsCurlQueue',self.worker(root,json.dumps(body),calls)),self.assertRaises(ValueError):harvest(root,cfg,'fixture-document-bad')
    self.assertFalse((root/'data/manifests/fixture-document-bad/consumption.json').exists())
 def test_unrecognized_document_shape_is_not_silently_discarded(self):
  with self.assertRaises(ValueError):parse_page(json.dumps(dict(rows=1,os=0,total=1,documents={'unknown':{'id':'1'}})),0,1)

 def test_discovery_mode_keeps_changed_versions_and_never_claims_full_coverage(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);cfg=self.prepare(root);config=json.loads(cfg.read_text());config['retain_incomplete_discovery']=True;cfg.write_text(json.dumps(config));calls=[]
   body=json.dumps(dict(rows=1,os=1,total=3,documents={'D1':{'id':'1','display_title':'Changed source title'}}))
   with patch('raed_agritrust.worldbank_document_catalog.WorldBankDocumentsCurlQueue',self.worker(root,body,calls)):result=harvest(root,cfg,'fixture-drift-discovery')
   self.assertEqual(result['status'],'declared_offsets_consumed_coverage_not_proved');self.assertFalse(result['unique_coverage_proved']);self.assertEqual(result['metadata_items'],1);self.assertEqual(result['returned_occurrences'],2);self.assertEqual(result['changed_payload_versions'],1)
   self.assertEqual(result['observed_advertised_totals'],[2,3]);original=json.loads((root/result['metadata_path']).read_text());variant=json.loads((root/result['changed_variants_path']).read_text());self.assertEqual(original['provider_record']['display_title'],'Synthetic catalogue entry');self.assertEqual(variant['provider_record']['display_title'],'Changed source title');self.assertEqual(len((root/result['occurrences_path']).read_text().splitlines()),2)

 def test_identical_discovery_overlap_is_not_an_extra_record_or_changed_version(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);cfg=self.prepare(root);config=json.loads(cfg.read_text());config['retain_incomplete_discovery']=True;cfg.write_text(json.dumps(config));calls=[]
   body=json.dumps(dict(rows=1,os=1,total=2,documents={'D1':{'id':'1','display_title':'Synthetic catalogue entry'}}))
   with patch('raed_agritrust.worldbank_document_catalog.WorldBankDocumentsCurlQueue',self.worker(root,body,calls)):result=harvest(root,cfg,'fixture-repeated-discovery')
   self.assertEqual(result['metadata_items'],1);self.assertEqual(result['repeated_identity_occurrences'],1);self.assertEqual(result['changed_payload_versions'],0);self.assertEqual((root/result['changed_variants_path']).read_text(),'');self.assertFalse(result['unique_coverage_proved'])
