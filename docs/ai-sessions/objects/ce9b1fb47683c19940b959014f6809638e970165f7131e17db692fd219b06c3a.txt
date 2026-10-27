from pathlib import Path
import json,tempfile,unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from raed_agritrust.worldbank_archive import harvest,parse_page,observation
from raed_agritrust.data_pipeline.contract import file_hash


def page(code='X',version='202607',value='0.100000000000000001',duplicate=False):
    row={'variable':[{'concept':k,'id':v,'value':label}for k,v,label in [('Country','XXX','Synthetic aggregate'),('Version',version,'Synthetic version'),('Series',code,'Synthetic series'),('Time','YR2000','2000')]],'value':'NUMBER'}
    rows=[row,row]if duplicate else[row]
    return json.dumps(dict(page=1,pages=1,per_page=10000,total=len(rows),lastupdated='synthetic',source={'id':'57','data':rows})).replace('"NUMBER"',value)


class ArchiveTests(unittest.TestCase):
    def prepare(self,root):
        raw=root/'data/raw';raw.mkdir(parents=True)
        rows=[dict(id='X',source={'id':'57','value':'Synthetic archive'},topics=[{'id':'1'}],unit='')]
        docs={'catalogue':[dict(page=1,pages=1,per_page=10,total=1),rows],
              'geography':[dict(page=1,pages=1,per_page=10,total=1),[{'id':'XXX','region':{'value':'Aggregates'}}]],
              'versions':dict(pages=1,total=2,source=[{'id':'57','concept':[{'id':'Version','variable':[{'id':'202607','value':'Synthetic July'},{'id':'202604','value':'Synthetic April'}]}]}])}
        cfg=dict(topic_id='1',expected_archive_series=1,max_pages_total=10,max_hours=1,reserve_bytes=0,transport={'module_sha256':file_hash(Path(__file__).resolve().parents[1]/'src/raed_agritrust/worldbank.py')})
        for name,data in docs.items():
            p=raw/(name+'.json');p.write_text(json.dumps(data));cfg[name]=dict(path=str(p.relative_to(root)),sha256=file_hash(p))
        p=root/'config.json';p.write_text(json.dumps(cfg));return p

    def queue(self,root,producer,calls):
        class Fake:
            def __init__(self,unused,plan):self.plan=plan
            def run(self):
                spec=self.plan['objects'][0];calls.append(spec['url']);body=producer(spec['url'])
                if body is None:return dict(status='partial',objects=[{'state':'blocked_access'}])
                p=root/spec['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)
                return dict(status='snapshot_complete',objects=[dict(state='downloaded_verified',sha256=file_hash(p))])
        return Fake

    def test_versions_are_distinct_keys_not_overwritten_or_knowledge(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);cfg=self.prepare(root);calls=[]
            with patch('raed_agritrust.worldbank_archive.WorldBankCurlQueue',self.queue(root,lambda u:page(version=urlsplit(u).path.split('/')[-2]),calls)):
                result=harvest(root,cfg,'fixture-two-versions')
            rows=[json.loads(x)for x in(root/result['observations_path']).read_text().splitlines()]
            self.assertEqual(result['completed_partitions'],2);self.assertEqual(result['observation_rows'],2)
            self.assertEqual({r['version_id']for r in rows},{'202607','202604'})
            self.assertTrue(all(r['value']['lexeme']=='0.100000000000000001'for r in rows));self.assertEqual(result['formal_R1'],0)
            self.assertTrue(all(r['geo_entity_type']=='aggregate'for r in rows))

    def test_wrong_version_duplicate_rows_and_string_values_do_not_publish(self):
        for producer in (lambda u:page(version='199001'),lambda u:page(version=urlsplit(u).path.split('/')[-2],duplicate=True),lambda u:page(version=urlsplit(u).path.split('/')[-2],value='"1.2"')):
            with self.subTest(),tempfile.TemporaryDirectory()as d:
                root=Path(d);cfg=self.prepare(root);calls=[]
                with patch('raed_agritrust.worldbank_archive.WorldBankCurlQueue',self.queue(root,producer,calls)):
                    result=harvest(root,cfg,'fixture-invalid-version')
                self.assertEqual(result['completed_partitions'],0);self.assertEqual(result['observation_rows'],0)

    def test_denial_stops_remaining_versions(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);cfg=self.prepare(root);calls=[]
            with patch('raed_agritrust.worldbank_archive.WorldBankCurlQueue',self.queue(root,lambda u:None,calls)):
                result=harvest(root,cfg,'fixture-denied-version')
            self.assertEqual(len(calls),1);self.assertEqual(result['completed_partitions'],0)
            self.assertEqual(result['series'][1]['status'],'deferred_access_or_resource_budget')

    def test_error_json_truncated_page_and_missing_dimension_rejected(self):
        with self.assertRaises(ValueError):parse_page('[{"message":"synthetic error"}]',1)
        data=json.loads(page());data['total']=2
        with self.assertRaises(ValueError):parse_page(json.dumps(data),1)
        _,rows=parse_page(page(),1);rows[0]['variable'].pop()
        with self.assertRaisesRegex(ValueError,'dimensions'):observation(rows[0],indicator_id='X',source_id='57',version_id='202607',geo_metadata={},raw_path='data/raw/fixture.json',raw_sha256='a'*64,ordinal=0)
