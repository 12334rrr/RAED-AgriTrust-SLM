from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from raed_agritrust.worldbank import parse_page,observation,WorldBankCurlQueue
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.acquisition import SCHEMA


class WorldBankTests(unittest.TestCase):
    def test_numeric_lexeme_null_and_aggregate_identity_are_preserved(self):
        text='[{"page":1,"pages":1,"total":2,"per_page":100},[{"indicator":{"id":"X"},"country":{"value":"Synthetic aggregate"},"countryiso3code":"XXA","date":"2020","value":0.100000000000000001,"unit":"","decimal":18},{"indicator":{"id":"X"},"country":{"value":"Synthetic economy"},"countryiso3code":"XXX","date":"2021","value":null}]]'
        _,rows=parse_page(text,1);geo={'XXA':{'region':{'value':'Aggregates'}}}
        kw=dict(indicator_id='X',source_id='2',geo_metadata=geo,raw_path='data/raw/fixture.json',raw_sha256='a'*64)
        a=observation(rows[0],ordinal=0,**kw);b=observation(rows[1],ordinal=1,**kw)
        self.assertEqual(a['value']['lexeme'],'0.100000000000000001');self.assertEqual(a['geo_entity_type'],'aggregate')
        self.assertEqual(b['value']['type'],'null');self.assertEqual(a['unit_original'],'')
        with self.assertRaisesRegex(ValueError,'outside selected'):observation(rows[0],ordinal=0,**{**kw,'indicator_id':'Y'})

    def test_error_response_wrong_page_and_truncated_count_rejected(self):
        for text in ('[{"message":[{"id":"120"}]}]', '[{"page":2,"pages":2,"total":2,"per_page":1},[]]',
                     '[{"page":1,"pages":1,"total":1,"per_page":100},[]]'):
            with self.assertRaises((ValueError,KeyError)):parse_page(text,1)

    def test_missing_three_letter_code_preserves_namespaced_upstream_id(self):
        _,rows=parse_page('[{"page":1,"pages":1,"total":1,"per_page":10},[{"indicator":{"id":"X"},"country":{"id":"ZZ","value":"Synthetic aggregate"},"countryiso3code":"","date":"2020","value":null}]]',1)
        row=observation(rows[0],indicator_id='X',source_id='2',geo_metadata={},raw_path='data/raw/fixture.json',raw_sha256='a'*64,ordinal=0)
        self.assertEqual(row['geo_entity_id'],'wb-country-id:ZZ')
        self.assertEqual(row['countryiso3code_original'],'');self.assertEqual(row['geo_entity_type'],'unclassified')

    def fixture(self,root):
        binary=root/'curl-fixture';binary.write_text('Synthetic pinned executable fixture')
        plan=dict(schema_version=SCHEMA,run_id='fixture-worldbank',spend_cap=0,sources=[dict(source_id='fixture')],
                  objects=[],allowed_hosts=['api.worldbank.org'],max_requests=2,max_attempts=2,
                  max_transfer_bytes=10000,expanded_max_bytes=10000,reserve_bytes=0,timeout_seconds=1,min_interval_seconds=0,
                  transport=dict(binary=str(binary),binary_sha256=file_hash(binary),version='8.7.1'))
        with patch('raed_agritrust.worldbank.subprocess.run',return_value=SimpleNamespace(stdout='curl 8.7.1 fixture')):
            q=WorldBankCurlQueue(root,plan)
        return q

    def test_curl_403_reaches_original_source_block_gate(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();q=self.fixture(root);spec=dict(object_id='one',source_id='fixture',url='https://api.worldbank.org/v2/topic',path='data/raw/fixture.json',format='json',max_bytes=1000,rights={'download':'yes'},dataset='Synthetic fixture')
            q.plan['objects']=[spec]
            def reject(command,**kw):
                Path(command[command.index('--output')+1]).write_text('{"error":"fixture"}')
                Path(command[command.index('--dump-header')+1]).write_bytes(b'HTTP/2 403\r\n\r\n')
                self.assertNotIn('--insecure',command);self.assertNotIn('--location',command)
                self.assertEqual(command[1],'--disable')
                return SimpleNamespace(stdout='403',returncode=22)
            with patch('raed_agritrust.worldbank.subprocess.run',side_effect=reject):result=q.run()
            self.assertEqual(result['objects'][0]['state'],'blocked_access')
            self.assertFalse((root/spec['path']).exists())

    def test_oversize_and_malformed_json_never_publish(self):
        for value in ('x'*1001,'not json'):
            with self.subTest(value=len(value)),tempfile.TemporaryDirectory()as d:
                root=Path(d).resolve();q=self.fixture(root);spec=dict(object_id='one',source_id='fixture',url='https://api.worldbank.org/v2/topic',path='data/raw/fixture.json',format='json',max_bytes=1000)
                def response(command,**kw):
                    Path(command[command.index('--output')+1]).write_text(value)
                    Path(command[command.index('--dump-header')+1]).write_bytes(b'HTTP/2 200\r\n\r\n')
                    return SimpleNamespace(stdout='200',returncode=0)
                with patch('raed_agritrust.worldbank.subprocess.run',side_effect=response),self.assertRaises((OSError,ValueError)):
                    q.download(spec,None,10000)
                self.assertFalse((root/spec['path']).exists())
