import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from raed_agritrust.figshare_oai import parse_response,request_url,BASE,harvest
from raed_agritrust.acquisition import Queue,SCHEMA,lease
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.contract import digest


def wrap(body,verb='ListSets'):
    return (f'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
            f'<request verb="{verb}">{BASE}</request>{body}</OAI-PMH>').encode()


class FigshareOAITests(unittest.TestCase):
    def test_full_thousand_page_seed_advances_with_explicit_new_budget(self):
        # Synthetic pages exercise the real cursor/plan/hash/identity replay.
        # Queue transport is replaced only to avoid 1001 fixture databases;
        # the separate real-Queue test enforces zero HTTP on verified replay.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prior='fixture-thousand-pages';old=root/'old.json'
            old.write_text(json.dumps(dict(verb='ListSets',max_pages=1000,min_interval_seconds=1.1,reserve_bytes=0)))
            parent=root/'data/interim'/prior;parent.mkdir(parents=True)
            rawdir=root/'data/raw';rawdir.mkdir(parents=True)
            for number in range(1000):
                raw=rawdir/f'{number}.xml'
                raw.write_bytes(wrap(f'<ListSets><set><setSpec>portal_{number}</setSpec><setName>Fixture</setName></set><resumptionToken>cursor-{number+1}</resumptionToken></ListSets>'))
                url=request_url('ListSets',token=f'cursor-{number}' if number else None)
                plan=dict(run_id=f'fixture-page-{number}',allowed_hosts=['api.figshare.com'],objects=[dict(object_id='one',path=str(raw.relative_to(root)),url=url)])
                (parent/f'_plan-{number:04d}.json').write_text(json.dumps(plan))
                state=root/'data/interim'/plan['run_id'];state.mkdir()
                (state/'_status.json').write_text(json.dumps(dict(plan_sha256=digest(plan),objects=[dict(state='downloaded_verified')])))
            cfg=root/'new.json';cfg.write_text(json.dumps({**json.loads(old.read_text()),'max_new_pages':1,'recovery':dict(run_id=prior,config_path='old.json',config_sha256=file_hash(old))}))
            called=[]
            class FakeQueue:
                def __init__(self,base,plan):self.plan=plan
                def run(self):
                    spec=self.plan['objects'][0];raw=root/spec['path'];called.append(spec['url'])
                    if not raw.exists():
                        self.asserted_new_page = 'cursor-1000' in spec['url']
                        if not self.asserted_new_page:raise AssertionError('incorrect continued cursor')
                        raw.parent.mkdir(parents=True,exist_ok=True)
                        raw.write_bytes(wrap('<ListSets><set><setSpec>portal_1000</setSpec><setName>Fixture</setName></set><resumptionToken completeListSize="1001"/></ListSets>'))
                    return dict(status='snapshot_complete',objects=[dict(id=spec['object_id'],state='downloaded_verified',sha256=file_hash(raw))])
            with patch('raed_agritrust.figshare_oai.Queue',FakeQueue),patch('raed_agritrust.figshare_oai.time.sleep') as sleep:
                result=harvest(root,cfg,'fixture-thousand-recovered')
            self.assertEqual(result['counts']['distinct_identifiers'],1001)
            self.assertEqual(result['replayed_pages'],1000);self.assertEqual(len(called),1001)
            sleep.assert_not_called()

    def test_recovery_replays_verified_raw_without_network_or_old_output_rewrite(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d).resolve();prior='fixture-old-oai';old=root/'old-config.json';old.write_text(json.dumps(dict(verb='ListSets',max_pages=2,min_interval_seconds=1.1,reserve_bytes=0)))
            raw=root/'data/raw/sets.xml';raw.parent.mkdir(parents=True);raw.write_bytes(wrap('<ListSets><set><setSpec>portal_1</setSpec><setName>Synthetic USDA</setName></set><resumptionToken completeListSize="1"/></ListSets>'))
            spec=dict(object_id='one',source_id='fixture',url=request_url('ListSets'),path='data/raw/sets.xml',format='xml',max_bytes=10000,rights={'download':'yes'},dataset='Synthetic metadata')
            plan=dict(schema_version=SCHEMA,run_id='fixture-old-page',spend_cap=0,sources=[dict(source_id='fixture')],objects=[spec],allowed_hosts=['api.figshare.com'],max_requests=2,max_attempts=2,max_transfer_bytes=10000,expanded_max_bytes=10000,reserve_bytes=0,timeout_seconds=1,min_interval_seconds=1.1)
            pp=root/'data/interim'/prior/'_plan-0000.json';pp.parent.mkdir(parents=True);pp.write_text(json.dumps(plan));queue=Queue(root,plan)
            db=queue.connect();db.execute("UPDATE object SET state='downloaded_verified',bytes=?,sha256=?",(raw.stat().st_size,file_hash(raw)));db.commit();queue.snapshot(db,'snapshot_complete');db.close()
            config={**json.loads(old.read_text()),'match_set_names':['USDA'],'recovery':dict(run_id=prior,config_path='old-config.json',config_sha256=file_hash(old))};cfg=root/'new-config.json';cfg.write_text(json.dumps(config));before=raw.read_bytes()
            with patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('verified recovery must not fetch')):
                result=harvest(root,cfg,'fixture-new-oai')
            self.assertEqual(result['counts']['distinct_identifiers'],1);self.assertEqual(raw.read_bytes(),before)
            self.assertEqual(result['matched_sets'][0]['identifier'],'portal_1')
            with lease(pp.parent/'_worker.lock'),self.assertRaisesRegex(ValueError,'live/unresolved OAI parent'):
                harvest(root,cfg,'fixture-live-recovery')

    def test_token_is_opaque_encoded_data_and_never_changes_host(self):
        token='https://example.invalid/?verb=evil&amp;secret=1'
        url=request_url('ListRecords',token=token)
        self.assertEqual(urlsplit(url).netloc,'api.figshare.com')
        self.assertEqual(parse_qs(urlsplit(url).query),{'verb':['ListRecords'],'resumptionToken':[token]})
        with self.assertRaises(ValueError):request_url('ListRecords')

    def test_complete_sets_and_terminal_empty_token(self):
        rows,token,attrs=parse_response(wrap('<ListSets><set><setSpec>portal_1</setSpec><setName>Fixture USDA</setName></set><resumptionToken completeListSize="1"/></ListSets>'),'ListSets')
        self.assertEqual(rows,[{'identifier':'portal_1','name':'Fixture USDA'}]);self.assertIsNone(token)
        self.assertEqual(attrs['completeListSize'],'1')

    def test_errors_unsafe_xml_and_wrong_service_are_not_success(self):
        for body in (wrap('<error code="badResumptionToken">expired</error>'),
                     b'<!DOCTYPE x [<!ENTITY x "boom">]><x/>',wrap('<ListSets/>').replace(BASE.encode(),b'https://example.invalid/oai')):
            with self.assertRaises(ValueError):parse_response(body,'ListSets')

    def test_selected_set_and_raw_dublin_core_values_are_preserved(self):
        body=wrap('<ListRecords><record><header><identifier>oai:figshare.com:article/1</identifier><datestamp>2026-10-27</datestamp><setSpec>portal_1</setSpec></header><metadata><dc xmlns="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:d="http://purl.org/dc/elements/1.1/"><d:description>Do not apply 0.5 mg/m² without conditions.</d:description><d:rights>unknown</d:rights></dc></metadata></record></ListRecords>','ListRecords')
        rows,_,_=parse_response(body,'ListRecords','portal_1')
        self.assertEqual(rows[0]['fields']['description'],['Do not apply 0.5 mg/m² without conditions.'])
        with self.assertRaisesRegex(ValueError,'outside frozen'):parse_response(body,'ListRecords','portal_2')

    def test_explicit_empty_record_partition_is_valid_but_not_a_broader_query(self):
        rows,token,attrs=parse_response(wrap('<error code="noRecordsMatch"/>','ListRecords'),'ListRecords','portal_1')
        self.assertEqual(rows,[]);self.assertIsNone(token);self.assertTrue(attrs['empty_partition'])
