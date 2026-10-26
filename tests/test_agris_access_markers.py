from copy import deepcopy
import unittest
from raed_agritrust.auto_release.agris_metadata import abstract_codes


class AccessMarkerTests(unittest.TestCase):
    def data(self):
        title='Wheat irrigation';abstract='The wheat crop was grown in soil and the results of the field experiment were compared with the control in the agricultural study. '*4
        licenses=['CC-BY-4.0','https://creativecommons.org/licenses/by/4.0/'];header={'license':licenses,'rights':['All metadata in this dataset can be freely reused.']}
        r=dict(source_hash='a'*64,record_type='document',metadata=dict(dataset_header=header,license_declarations=['info:eu-repo/semantics/openAccess']+licenses,abstracts=[{'text':abstract}],titles=[{'text':title}],evidence_class='research_abstract',language='en'),content={'text':title+'\n\n'+abstract.strip()},upstream_locator={'path':'data/raw/test.xml','type':'agris'})
        c=dict(char_start=0,char_end=len(r['content']['text']));rules=dict(compatible_record_licenses=licenses+['info:eu-repo/semantics/openAccess','http://purl.org/coar/access_right/c_abf2'],minimum_english_abstract_chars=200,minimum_english_words=30,minimum_english_function_words=4,minimum_chinese_characters=60,minimum_chunk_abstract_overlap_chars=100,additional_high_risk_pattern=r'\bpesticides?\b')
        return r,c,{'data/raw/test.xml':{'sha256':'a'*64}},rules

    def test_exact_marker_is_compatible_only_with_an_independent_metadata_grant(self):
        r,c,p,rules=self.data();self.assertEqual(abstract_codes(r,c,p,rules),[])
        r['metadata']['dataset_header']['rights']=[]
        self.assertIn('metadata_header_scope_not_supported',abstract_codes(r,c,p,rules))

    def test_restrictions_unknown_markers_and_notice_remain_quarantined(self):
        for value in ['info:eu-repo/semantics/closedAccess','info:eu-repo/semantics/openAccess/','openAccess','https://creativecommons.org/licenses/by-nc/4.0/','All rights reserved']:
            with self.subTest(value=value):
                r,c,p,rules=self.data();r['metadata']['license_declarations'].insert(0,value)
                self.assertIn('record_rights_exception_or_unknown',abstract_codes(r,c,p,rules))
