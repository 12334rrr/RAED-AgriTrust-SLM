"""A missing projection field is restored only from matching frozen evidence."""
from copy import deepcopy
import unittest
from raed_agritrust.auto_release.legacy_provenance import restored_row
from raed_agritrust.data_pipeline.contract import digest,text_hash,seal


class LegacyProvenanceTests(unittest.TestCase):
    def fixture(self):
        text='Wheat growth was measured in irrigated soil.'
        parent=dict(record_id='r'*64,doc_id='d'*64,source_family='f'*64,split='train',content={'text':text},source_hash='a'*64,original_text_hash='b'*64,original_text_ref='sqlite:original',upstream_locator={'dataset':'fixture','path':'data/raw/fixture.json','position':0},record_type='document')
        chunk=dict(record_id=parent['record_id'],doc_id=parent['doc_id'],source_family=parent['source_family'],split='train',text=text,text_sha256=text_hash(text),chunker_version='fixture-v1',char_start=0,char_end=len(text),position={'section':0},title_path=[],source_id=None)
        chunk['chunk_id']=digest([chunk['doc_id'],text_hash(text),chunk['chunker_version'],0,len(text),text_hash(text)]);seal(chunk)
        projection=seal({k:chunk[k] for k in ('chunk_id','doc_id','text','split','position','title_path','source_id')})
        permission={'decision_ref':'verified-decision','ledger_ref':['frozen-ledger#sid']};source={'source_id':'effective-source','license_family':'cc-by','license_version':'4.0'}
        return projection,chunk,parent,'effective-source',permission,source

    def test_effective_source_is_preserved_separately_from_old_null(self):
        args=self.fixture();r=restored_row(*args)
        self.assertEqual(r['source_id'],'effective-source');self.assertIsNone(r['baseline_source_id'])
        self.assertEqual(r['source_family'],'f'*64);self.assertEqual(r['upstream_locator']['position'],0)
        self.assertEqual(r['rights_decision_ref'],'verified-decision');self.assertEqual(r['char_end'],len(r['text']))
        self.assertFalse(r['human_review_performed']);self.assertEqual(r['evidence_level'],'legacy_qa_or_document_uncalibrated')

    def test_sealed_but_different_projection_is_rejected(self):
        args=list(self.fixture());args[0]['text']='Unrelated evidence.';seal(args[0])
        with self.assertRaisesRegex(ValueError,'disagreement'):restored_row(*args)

    def test_raw_tampering_and_parent_family_mismatch_are_rejected(self):
        args=list(self.fixture());args[1]['char_end']=1
        with self.assertRaisesRegex(ValueError,'row hash'):restored_row(*args)
        args=list(self.fixture());args[2]['source_family']='x'*64
        with self.assertRaisesRegex(ValueError,'parent identity'):restored_row(*args)

    def test_mapping_and_span_are_not_inferred(self):
        args=list(self.fixture());args[3]=''
        with self.assertRaisesRegex(ValueError,'mapping'):restored_row(*args)
        args=list(self.fixture());args[1]['char_end']=1;seal(args[1])
        with self.assertRaisesRegex(ValueError,'range/text'):restored_row(*args)
