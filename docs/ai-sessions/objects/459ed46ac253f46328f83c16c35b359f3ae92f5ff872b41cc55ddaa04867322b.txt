from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tempfile,unittest
from raed_agritrust.worldbank_documents import WorldBankDocumentsCurlQueue
from raed_agritrust.acquisition import SCHEMA
from raed_agritrust.data_pipeline.contract import file_hash

class DocumentTransportTests(unittest.TestCase):
 def fixture(self,root):
  binary=root/'curl-fixture';binary.write_text('Synthetic executable fixture')
  plan=dict(schema_version=SCHEMA,run_id='fixture-document-api',spend_cap=0,sources=[dict(source_id='fixture')],objects=[],allowed_hosts=['search.worldbank.org'],max_requests=2,max_attempts=2,max_transfer_bytes=10000,expanded_max_bytes=10000,reserve_bytes=0,timeout_seconds=1,min_interval_seconds=0,transport=dict(binary=str(binary),binary_sha256=file_hash(binary),version='8.7.1'))
  with patch('raed_agritrust.worldbank_documents.subprocess.run',return_value=SimpleNamespace(stdout='curl 8.7.1 fixture')):q=WorldBankDocumentsCurlQueue(root,plan)
  return q
 def test_public_html_keeps_verified_tls_and_denial_stops_queue(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);q=self.fixture(root);spec=dict(object_id='one',source_id='fixture',url='https://search.worldbank.org/api',path='data/raw/fixture.html',format='html',max_bytes=1000,rights={'download':'yes'},dataset='Synthetic document fixture');q.plan['objects']=[spec]
   def deny(command,**kw):
    self.assertEqual(command[1],'--disable');self.assertNotIn('--insecure',command);self.assertNotIn('--location',command)
    Path(command[command.index('--output')+1]).write_text('Denied');Path(command[command.index('--dump-header')+1]).write_bytes(b'HTTP/2 403\r\n\r\n');return SimpleNamespace(stdout='403',returncode=22)
   with patch('raed_agritrust.worldbank_documents.subprocess.run',side_effect=deny):s=q.run()
   self.assertEqual(s['objects'][0]['state'],'blocked_access');self.assertFalse((root/spec['path']).exists())
 def test_redirects_unrelated_hosts_and_truncated_success_are_refused(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);q=self.fixture(root);spec=dict(object_id='one',source_id='fixture',url='https://example.invalid/api',path='data/raw/fixture.txt',format='text',max_bytes=1000)
   with self.assertRaises(ValueError):q.download(spec,None,1000)
   spec['url']='https://search.worldbank.org/robots.txt'
   for code,length in ((302,3),(200,5)):
    def respond(command,**kw):
     Path(command[command.index('--output')+1]).write_text('abc');Path(command[command.index('--dump-header')+1]).write_bytes(f'HTTP/2 {code}\r\nContent-Length: {length}\r\n\r\n'.encode());return SimpleNamespace(stdout=str(code),returncode=0)
    with patch('raed_agritrust.worldbank_documents.subprocess.run',side_effect=respond),self.assertRaises(ValueError):q.download(spec,None,1000)
   self.assertFalse((root/spec['path']).exists())
