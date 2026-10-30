import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.auto_release.wiki_prose import policy_basis,attribution,derived_parent
from raed_agritrust.data_pipeline.contract import seal,text_hash,file_hash,validate_record


class WikiProseReleaseTests(unittest.TestCase):
    def test_incomplete_or_changed_policy_manifest_cannot_grant_a_scope(self):
        with tempfile.TemporaryDirectory()as temp:
            root=Path(temp).resolve();p=root/'terms.json';p.write_text(json.dumps(dict(status='cached',records=[])))
            ref=dict(path='terms.json',sha256=file_hash(p))
            with self.assertRaises(ValueError):policy_basis(root,ref)
            p.write_text('{}')
            with self.assertRaisesRegex(ValueError,'changed'):policy_basis(root,ref)

    def row(self):
        return dict(record_id='7'*64,parent_record_id='1'*64,parent_doc_version=text_hash('source wikitext'),
            original_source_ref=dict(path='fixture.sqlite',sha256='a'*64),title='Wheat',language='en',
            parsed=dict(parser_version='fixture',text='Wheat grows in suitable soil.',text_sha256=text_hash('Wheat grows in suitable soil.')),
            source_attribution=dict(canonical_url='https://en.wikipedia.org/w/index.php?curid=1',revision_url='https://en.wikipedia.org/w/index.php?oldid=2',
                page_id='1',revision_id='2',revision_timestamp='2026-10-01T00:00:00Z',license_declarations=['CC-BY-SA-4.0']))

    def test_attribution_retains_article_revision_license_and_changes(self):
        result=attribution(self.row());self.assertIn('curid=1',result['source_url']);self.assertIn('oldid=2',result['revision_url'])
        self.assertEqual(result['license_name'],'CC-BY-SA-4.0');self.assertIn('remains CC BY-SA 4.0',result['changes'])
        self.assertIn('action=history',result['history_url'])

    def test_derived_parent_is_resealed_and_keeps_original_raw_source(self):
        old=seal(dict(schema_version='unified-agri-v1',record_id='1'*64,doc_id='2'*64,snapshot_id='3'*64,source_hash='4'*64,
            original_text_hash=text_hash('source wikitext'),record_type='document',source_id='wikimedia-current-enwiki',
            content=dict(text='source wikitext'),metadata={},quality=dict(status='agri_candidate',terminal_state='content_candidate'),
            upstream_locator=dict(type='wiki',path='source.xml.bz2'),rights=dict(original='unknown')))
        row=self.row();new=derived_parent(old,row,'5'*64,dict(index='scope_only'),'6'*64,'scoped-prose')
        validate_record(new);self.assertEqual(old['content']['text'],'source wikitext')
        self.assertEqual(new['content']['text'],row['parsed']['text']);self.assertEqual(new['source_hash'],old['source_hash'])
        self.assertEqual(new['source_id'],'scoped-prose');self.assertEqual(old['source_id'],'wikimedia-current-enwiki')
        self.assertEqual(new['metadata']['wiki_derivation']['original_source_id'],old['source_id'])
