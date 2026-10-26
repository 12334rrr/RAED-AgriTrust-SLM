import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy
from raed_agritrust.catalog_assets import connect,consume_page,summary,selected_items,recovery_sources
from raed_agritrust.data_pipeline.contract import file_hash,digest


class CatalogTests(unittest.TestCase):
    def test_recovery_cannot_change_scope_permissions_checksum_or_size(self):
        spec=dict(object_id='page-0001',source_id='catalog',url='https://cgspace.cgiar.org/api?page=1',
                  path='data/raw/old/1.json',rights={'download':'yes','index':'unknown'},
                  format='json',expected_sha256='a'*64,expected_bytes=500,max_bytes=1000)
        plan=dict(run_id='old-run',objects=[spec],spend_cap=0,allowed_hosts=['cgspace.cgiar.org'],
                  max_attempts=3,max_transfer_bytes=10000,min_interval_seconds=2)
        retry=deepcopy(plan);retry.update(run_id='new-run',recovery_of=dict(run_id='old-run',plan_sha256=digest(plan)))
        retry['objects'][0]['path']='data/raw/new/1.json'
        self.assertEqual(len(recovery_sources(plan,[retry])),2)
        for key,value in [('expected_sha256',None),('max_bytes',2000),('url','https://other.invalid/1'),('rights',{'download':'yes','index':'yes'})]:
            changed=deepcopy(retry);changed['objects'][0][key]=value
            with self.assertRaises(ValueError):recovery_sources(plan,[changed])
        changed=deepcopy(retry);changed['recovery_of']['plan_sha256']='b'*64
        with self.assertRaises(ValueError):recovery_sources(plan,[changed])

    def test_pagination_versions_occurrences_and_license_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp);db=connect(directory/'catalog.sqlite','plan')
            self.addCleanup(db.close)
            def page(n,license):
                item=dict(uuid='12345678-1234-1234-1234-123456789abc',type='item',name='Wheat guide',metadata={'dcterms.license':[{'value':license}],'dcterms.type':[{'value':'Manual'}]})
                p=directory/(str(n)+'.json');p.write_text(json.dumps({'_embedded':{'searchResult':{'page':{'number':n,'size':100,'totalElements':2},'_embedded':{'objects':[{'_embedded':{'indexableObject':item}}]}}}}));return p
            p=page(0,'CC-BY-4.0');consume_page(db,p,'data/raw/0.json',file_hash(p),0)
            self.assertFalse(consume_page(db,p,'data/raw/0.json',file_hash(p),0))
            self.assertEqual(len(list(selected_items(db))),1)
            p=page(1,'Copyrighted; all rights reserved');consume_page(db,p,'data/raw/1.json',file_hash(p),1)
            counts=summary(db,2,2)
            self.assertEqual(counts['metadata_items'],1);self.assertEqual(counts['item_versions'],2)
            self.assertEqual(counts['repeated_occurrences'],1)
            self.assertFalse(counts['unique_matches_initial_count'])
            self.assertEqual(list(selected_items(db)),[])

    def test_drift_and_unknown_schema_are_not_committed(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp);db=connect(directory/'a.sqlite','one');self.addCleanup(db.close)
            p=directory/'bad.json';p.write_text('{}')
            with self.assertRaisesRegex(ValueError,'drift'):consume_page(db,p,'data/raw/a.json','0'*64,0)
            with self.assertRaises(KeyError):consume_page(db,p,'data/raw/a.json',file_hash(p),0)
            self.assertEqual(summary(db,1,100)['normalized_pages'],0)
            with self.assertRaisesRegex(ValueError,'plan changed'):connect(directory/'a.sqlite','two')


if __name__=='__main__':unittest.main()
