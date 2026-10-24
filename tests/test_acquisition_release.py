"""License scope and file-level dashboard safeguards use synthetic objects."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.auto_release.acquisition_wave import article_basis
from raed_agritrust.dashboard.raw import RawReader
from raed_agritrust.dashboard.registration import register_batch


class ArticleRightsTests(unittest.TestCase):
    def test_article_license_and_metadata_must_agree_and_be_hash_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);raw=root/'data/raw/p.xml';raw.parent.mkdir(parents=True)
            raw.write_text('<article><front><article-meta><article-id pub-id-type="pmc">1</article-id><permissions><license><p>https://creativecommons.org/licenses/by/4.0/</p></license></permissions></article-meta></front><body><p>Wheat crop research does not prove a prescription.</p></body></article>')
            meta=root/'data/raw/meta.json';meta.write_text(json.dumps(dict(license_code='CC BY',is_pmc_openaccess=True,is_retracted=False)))
            obj=dict(path='data/raw/p.xml',format='jats',license_name='CC BY',rights_evidence_refs=['data/raw/meta.json'],
                object_id='PMC1.1.xml',url='https://pmc-oa-opendata.s3.amazonaws.com/PMC1.1/PMC1.1.xml',metadata_sha256=hashlib.sha256(meta.read_bytes()).hexdigest())
            result=article_basis(root,obj)
            self.assertEqual(result['verdict']['index'],'yes')
            for p in ('train','distill','redistribute','external_teacher'):self.assertEqual(result['verdict'][p],'unknown')
            obj['license_name']='CC BY-NC-ND'
            with self.assertRaisesRegex(ValueError,'do not agree'):article_basis(root,obj)
            obj['license_name']='CC BY';meta.write_text('{}')
            with self.assertRaisesRegex(ValueError,'changed'):article_basis(root,obj)

    def test_file_asset_is_one_metadata_preview_not_fictional_parsed_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'data/raw/p.bz2';p.parent.mkdir(parents=True);p.write_bytes(b'opaque binary')
            register_batch(root,[dict(path='data/raw/p.bz2',adapter='file_asset',dataset='原件[尚未解析]',source_id='fixture',parsed_records=None)])
            payload=json.loads((root/'data/manifests/dashboard-raw-extensions.json').read_text())
            reader=RawReader(root,payload);result=reader.page(reader.paths['data/raw/p.bz2'])
            self.assertEqual(len(result['items']),1)
            self.assertEqual(result['items'][0]['json']['preview_kind'],'file_metadata_only')

if __name__=='__main__':unittest.main()
