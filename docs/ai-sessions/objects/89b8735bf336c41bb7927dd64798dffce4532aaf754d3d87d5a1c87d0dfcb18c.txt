from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.parse

from raed_agritrust.data_pipeline.contract import file_hash,digest
from raed_agritrust.worldbank_series import harvest


class WorldBankSeriesTests(unittest.TestCase):
    def test_verified_cached_response_is_consumed_without_redownload(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();cfg=self.prepare(root);raw=root/'data/raw/held.json';raw.write_text(self.page('X'))
            spec=dict(object_id='observations',url='https://api.worldbank.org/v2/country/all/indicator/X?source=2&format=json&per_page=10000&page=1',path='data/raw/held.json',rights={'download':'yes'})
            plan={'objects':[spec]};pp=root/'held-plan.json';sp=root/'held-state.json';pp.write_text(json.dumps(plan))
            sp.write_text(json.dumps({'plan_sha256':digest(plan),'objects':[{'id':'observations','state':'downloaded_verified','spec':spec,'sha256':file_hash(raw),'bytes':raw.stat().st_size}]}))
            config=json.loads(cfg.read_text());config['cached_queues']=[dict(plan='held-plan.json',plan_sha256=file_hash(pp),status='held-state.json',status_sha256=file_hash(sp))];cfg.write_text(json.dumps(config))
            with patch('raed_agritrust.worldbank_series.WorldBankCurlQueue',side_effect=AssertionError('cached page must not transfer')):
                result=harvest(root,cfg,'fixture-cached-run')
            self.assertEqual(result['observation_rows'],1);self.assertEqual(result['cached_queue_count'],1)
            row=json.loads((root/result['observations_path']).read_text());self.assertEqual(row['source_path'],'data/raw/held.json')

    def prepare(self,root,codes=('X',)):
        raw=root/'data/raw';raw.mkdir(parents=True)
        catalog=raw/'catalog.json';geo=raw/'geo.json'
        rows=[dict(id=code,source={'id':'2','value':'Synthetic source'},topics=[{'id':'1'}],unit='')for code in codes]
        catalog.write_text(json.dumps([dict(page=1,pages=1,total=len(rows),per_page=100),rows]))
        geo.write_text(json.dumps([dict(page=1,pages=1,total=1,per_page=100),[{'id':'XXX','region':{'value':'Synthetic region'}}]]))
        cfg=root/'config.json';cfg.write_text(json.dumps(dict(catalogue={'path':'data/raw/catalog.json','sha256':file_hash(catalog)},geography={'path':'data/raw/geo.json','sha256':file_hash(geo)},topic_id='1',transport={'module_sha256':file_hash(Path(__file__).resolve().parents[1]/'src/raed_agritrust/worldbank.py')},max_pages_total=10,max_hours=1,reserve_bytes=0)))
        return cfg

    def fake_queue(self,root,producer,calls):
        class FakeQueue:
            def __init__(self,unused,plan):self.plan=plan
            def run(self):
                spec=self.plan['objects'][0];calls.append(spec['url']);body=producer(spec['url'])
                if body is None:return {'status':'partial_ready','objects':[{'state':'blocked_access'}]}
                p=root/spec['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)
                return {'status':'snapshot_complete','objects':[{'state':'downloaded_verified','sha256':file_hash(p)}]}
        return FakeQueue

    def page(self,code,period='2020',source='2'):
        return ('[{"page":1,"pages":1,"total":1,"per_page":10000,"sourceid":"'+source+'"},'
                '[{"indicator":{"id":"'+code+'"},"country":{"value":"Synthetic economy"},'
                '"countryiso3code":"XXX","date":"'+period+'","value":0.100000000000000001,"unit":""}]]')

    def test_whole_series_exports_exact_decimal_and_no_knowledge_count(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();cfg=self.prepare(root);calls=[]
            with patch('raed_agritrust.worldbank_series.WorldBankCurlQueue',self.fake_queue(root,lambda u:self.page('X'),calls)):
                result=harvest(root,cfg,'fixture-statistical-run')
            self.assertEqual(result['normalized_datasets'],1);self.assertEqual(result['observation_rows'],1)
            self.assertEqual(result['formal_R1'],0);self.assertEqual(len(calls),1)
            row=json.loads((root/result['observations_path']).read_text())
            self.assertEqual(row['value']['lexeme'],'0.100000000000000001');self.assertEqual(row['geo_entity_type'],'country_or_economy')
            with self.assertRaises(FileExistsError):harvest(root,cfg,'fixture-statistical-run')

    def test_wrong_archived_source_is_isolated_and_next_series_can_complete(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();cfg=self.prepare(root,('X','Y'));calls=[]
            with patch('raed_agritrust.worldbank_series.WorldBankCurlQueue',self.fake_queue(root,lambda u:self.page('X',source='57')if '/X?'in u else self.page('Y'),calls)):
                result=harvest(root,cfg,'fixture-source-run')
            self.assertEqual(result['normalized_datasets'],1);self.assertEqual(result['observation_rows'],1)
            self.assertEqual(result['status'],'partial_statistical_partition')
            self.assertIn('different data source',result['series'][0]['reason'])

    def test_access_denial_stops_remaining_host_requests(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();cfg=self.prepare(root,('X','Y'));calls=[]
            with patch('raed_agritrust.worldbank_series.WorldBankCurlQueue',self.fake_queue(root,lambda u:None,calls)):
                result=harvest(root,cfg,'fixture-denied-run')
            self.assertEqual(len(calls),1);self.assertEqual(result['normalized_datasets'],0)
            self.assertEqual(result['series'][1]['status'],'deferred_access_or_resource_budget')

    def test_duplicate_keys_do_not_inflate_complete_series(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();cfg=self.prepare(root);calls=[]
            data=json.loads(self.page('X'));data[0]['total']=2;data[1]*=2;body=json.dumps(data)
            with patch('raed_agritrust.worldbank_series.WorldBankCurlQueue',self.fake_queue(root,lambda u:body,calls)):
                result=harvest(root,cfg,'fixture-duplicate-run')
            self.assertEqual(result['normalized_datasets'],0);self.assertEqual(result['observation_rows'],0)
            self.assertEqual(result['staged_partial_rows'],1)
