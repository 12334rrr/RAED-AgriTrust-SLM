"""License versions do not bypass identity, scope, rights or safety checks."""
from pathlib import Path
import hashlib
import json
import tempfile
import unittest
from raed_agritrust.auto_release.licensed_articles import article_basis, license_uri, narrative_codes, assert_source_version, URLS
from raed_agritrust.data_pipeline.contract import file_hash


class LicensedArticleTests(unittest.TestCase):
    def make(self,root,label='CC-BY-3.0',*,statement=None,article_type='research-article',extra=''):
        path=root/'data/raw/article.xml';path.parent.mkdir(parents=True,exist_ok=True)
        uri=URLS.get(label,label)
        statement=statement or f'This is an open-access article under <ext-link xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="{uri}">the Creative Commons license</ext-link>.'
        path.write_text(f'<article article-type="{article_type}"><front><article-meta><article-id pub-id-type="pmc">1</article-id><title-group><article-title>Wheat irrigation research</article-title></title-group><contrib-group><contrib contrib-type="author"><name><surname>Researcher</surname><given-names>A</given-names></name></contrib></contrib-group><permissions><copyright-statement>Fixture copyright notice</copyright-statement><license><license-p>{statement}</license-p></license></permissions></article-meta></front><body><p>Wheat crop growth was measured in irrigated soil.</p>{extra}</body></article>')
        md5=hashlib.md5(path.read_bytes(),usedforsecurity=False).hexdigest();meta=root/'data/raw/metadata.json'
        code='CC0' if label=='CC0-1.0' else 'CC BY'
        meta.write_text(json.dumps(dict(license_code=code,is_pmc_openaccess=True,is_retracted=False,pmcid='PMC1',xml_url=f's3://pmc-oa-opendata/PMC1.1/PMC1.1.xml?md5={md5}')))
        obj=dict(path='data/raw/article.xml',format='jats',object_id='PMC1.1.xml',url='https://pmc-oa-opendata.s3.amazonaws.com/PMC1.1/PMC1.1.xml',expected_md5=md5,
                 license_name=code,rights_evidence_refs=['data/raw/metadata.json'],metadata_sha256=file_hash(meta))
        return obj,dict(licenses={key:{} for key in URLS})

    def test_all_reviewed_versions_keep_actual_version_and_not_other_purposes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for label in URLS:
                obj,terms=self.make(root,label);basis=article_basis(root,obj,terms)
                self.assertEqual(basis['license_name'],label)
                self.assertEqual(basis['verdict']['index'],'yes')
                for p in ('train','distill','redistribute','external_teacher'):self.assertEqual(basis['verdict'][p],'unknown')
                self.assertEqual(basis['attribution']['title'],'Wheat irrigation research')
                self.assertEqual(basis['attribution']['authors'],['A Researcher'])
                self.assertEqual(basis['attribution']['copyright_notices'],['Fixture copyright notice'])

    def test_scheme_and_slash_aliases_do_not_change_license_version(self):
        self.assertEqual(license_uri('http://creativecommons.org/licenses/by/2.0'),'CC-BY-2.0')
        for uri in ['https://creativecommons.org/licenses/by-nc/4.0/','https://creativecommons.org/licenses/by/3.0/us/',
                    'https://creativecommons.org.evil.invalid/licenses/by/4.0/','https://creativecommons.org/licenses/by/4.0/?grant=yes']:
            self.assertIsNone(license_uri(uri))

    def test_metadata_disagreement_mutation_and_retraction_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();obj,terms=self.make(root,'CC0-1.0');obj['license_name']='CC BY'
            with self.assertRaisesRegex(ValueError,'does not agree'):article_basis(root,obj,terms)
            obj,terms=self.make(root);meta=root/'data/raw/metadata.json';d=json.loads(meta.read_text());d['is_retracted']=True;meta.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,'changed'):article_basis(root,obj,terms)
            obj['metadata_sha256']=file_hash(meta)
            with self.assertRaisesRegex(ValueError,'does not agree'):article_basis(root,obj,terms)

    def test_secondary_and_mixed_or_data_only_grants_are_not_article_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for statement in ['The data are dedicated under https://creativecommons.org/publicdomain/zero/1.0/',
                              'This article uses https://creativecommons.org/licenses/by/3.0/ and https://creativecommons.org/licenses/by/4.0/',
                              'This article uses https://creativecommons.org/licenses/by-nc/4.0/']:
                obj,terms=self.make(root,statement=statement)
                with self.assertRaises(ValueError):article_basis(root,obj,terms)
            obj,terms=self.make(root,extra='<fig><permissions><license>other terms</license></permissions></fig>')
            with self.assertRaisesRegex(ValueError,'secondary'):article_basis(root,obj,terms)
            obj,terms=self.make(root,article_type='correction')
            with self.assertRaisesRegex(ValueError,'not ordinary'):article_basis(root,obj,terms)

    def test_checksum_bound_identity_mismatch_is_not_repaired_by_a_license(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();obj,terms=self.make(root);meta=root/'data/raw/metadata.json';d=json.loads(meta.read_text());d['pmcid']='PMC2';meta.write_text(json.dumps(d));obj['metadata_sha256']=file_hash(meta)
            with self.assertRaisesRegex(ValueError,'identity disagrees'):article_basis(root,obj,terms)

    def test_narrative_scope_excludes_tables_and_plural_pesticide_application(self):
        row=dict(content={'text':'Wheat field research.'},metadata=dict(evidence_class='research_fulltext',source_positions=[{'kind':'table','xpath':'/article/body/table-wrap[1]','char_start':10,'char_end':20}]))
        self.assertIn('media_table_or_caption_scope_excluded',narrative_codes(row,{'text':'Wheat evidence for this field.','char_start':0,'char_end':12},r'\bpesticides?\b'))
        self.assertEqual(narrative_codes(row,{'text':'Wheat evidence for this field.','char_start':25,'char_end':40},r'\bpesticides?\b'),[])
        row['content']['text']='Pesticides were sprayed on wheat.'
        self.assertIn('application_or_pesticide_conditions_not_approved',narrative_codes(row,{'text':'Wheat evidence for this field.','char_start':25,'char_end':40},r'\bpesticides?\b'))

    def test_reviewed_bytes_must_be_the_normalized_version(self):
        assert_source_version({'source_hash':'a'*64},{'article_sha256':'a'*64})
        with self.assertRaisesRegex(ValueError,'normalized source version'):
            assert_source_version({'source_hash':'a'*64},{'article_sha256':'b'*64})

    def test_nested_media_block_cannot_pass_as_ordinary_paragraph(self):
        row=dict(content={'text':'Wheat evidence.'},metadata=dict(evidence_class='research_fulltext',source_positions=[]))
        chunk=dict(text='Wheat evidence for this field.',char_start=0,char_end=10)
        self.assertIn('nested_media_block_scope_excluded',narrative_codes(row,chunk,r'\bpesticides?\b',[dict(char_start=5,char_end=20)]))
        self.assertNotIn('nested_media_block_scope_excluded',narrative_codes(row,chunk,r'\bpesticides?\b',[dict(char_start=10,char_end=20)]))

    def test_adjacent_ali_reference_and_prose_keep_the_exact_uri(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            obj,terms=self.make(root,statement='<ali:license_ref xmlns:ali="http://www.niso.org/schemas/ali/1.0/">https://creativecommons.org/licenses/by/4.0/</ali:license_ref><p>This article permits reuse with attribution.</p>')
            basis=article_basis(root,obj,terms)
            self.assertEqual(basis['license_name'],'CC-BY-4.0')
            self.assertIn('/4.0/ This article',basis['license_statement']['text'])
