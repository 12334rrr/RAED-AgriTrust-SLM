import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
from raed_agritrust.dashboard.quality_review import detail
from raed_agritrust.dashboard.data import DashboardError
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.data_pipeline.contract import text_hash

class QualityReviewTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve();self.cid='a'*64
  self.l=self.root/'data/processed/language';self.f=self.root/'data/processed/fields';self.l.mkdir(parents=True);self.f.mkdir(parents=True)
  self.chunk=dict(chunk_id=self.cid,text='Wheat under irrigation.',doc_version='v')
  (self.l/'field-language-review.jsonl').write_text(json.dumps(dict(chunk_id=self.cid,text_sha256=text_hash(self.chunk['text']),status='pending',original_declared_language='en'))+'\n')
  (self.f/'fields.jsonl').write_text(json.dumps(dict(chunk_id=self.cid,text_sha256=text_hash(self.chunk['text']),doc_version='v',scopes=[],limitation='<script>untrusted data</script>'))+'\n')
  dump(self.l/'manifest.json',dict(outputs=[binding(self.root,self.l/'field-language-review.jsonl')]))
  lr=binding(self.root,self.l/'manifest.json')
  dump(self.f/'manifest.json',dict(active_snapshot='active',corpus_sha256='corpus',inputs=[lr],outputs=[binding(self.root,self.f/'fields.jsonl')]))
  self.pointer=self.root/'data/manifests/active-data-quality-review.json';self.pointer.parent.mkdir(parents=True)
  self.link=dict(schema_version='active-data-quality-review-v1',active_snapshot='active',corpus_sha256='corpus',review_run='review',language_manifest=lr,fields_manifest=binding(self.root,self.f/'manifest.json'));dump(self.pointer,self.link)
  self.active=patch('raed_agritrust.dashboard.quality_review._active',return_value=({'run_id':'active'},{'corpus_sha256':'corpus'},self.root));self.active.start();self.addCleanup(self.active.stop)
  self.view=patch('raed_agritrust.dashboard.quality_review.View');v=self.view.start();self.addCleanup(self.view.stop);self.v=v.return_value;self.v.get.return_value=self.chunk
 def test_review_rechecks_current_text_and_does_not_grant_r1(self):
  r=detail(self.root,self.cid,'active');self.assertEqual(r['status'],'ready');self.assertEqual(r['formal_R1'],0);self.assertIn('<script>',r['scoped_fields']['limitation'])
 def test_changed_sidecar_or_snapshot_refused(self):
  (self.f/'fields.jsonl').write_text('changed')
  with self.assertRaises(DashboardError):detail(self.root,self.cid)
  self.link['active_snapshot']='old';dump(self.pointer,self.link)
  with self.assertRaises(DashboardError):detail(self.root,self.cid)
 def test_drifted_document_and_excluded_member_refused(self):
  self.v.get.return_value=dict(self.chunk,doc_version='new')
  with self.assertRaises(DashboardError):detail(self.root,self.cid)
  self.v.get.side_effect=ValueError('excluded')
  with self.assertRaises(DashboardError):detail(self.root,self.cid)
 def test_no_review_does_not_imply_pass(self):
  r=detail(self.root,'b'*64);self.assertEqual(r['status'],'not_reviewed');self.assertEqual(r['formal_R1'],0)
 def test_invalid_id_refused(self):
  with self.assertRaises(DashboardError):detail(self.root,'../../secret')
 def test_http_invalid_id_is_400_and_host_checks_remain(self):
  from http.server import ThreadingHTTPServer
  from raed_agritrust.dashboard.server import handler_for
  from urllib.request import urlopen,Request
  from urllib.error import HTTPError
  import threading
  server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(SimpleNamespace(root=self.root)));t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
  try:
   url=f'http://127.0.0.1:{server.server_port}/api/global-quality?id=bad'
   with self.assertRaises(HTTPError) as e:urlopen(url)
   self.assertEqual(e.exception.code,400)
   with self.assertRaises(HTTPError) as e:urlopen(Request(url,headers={'Host':'external.invalid'}))
   self.assertEqual(e.exception.code,403)
  finally:server.shutdown();server.server_close();t.join()
