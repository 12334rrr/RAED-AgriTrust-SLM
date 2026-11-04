"""Version, purpose and actual legal evidence must agree before recovery."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from raed_agritrust import open_license_training as terms
from raed_agritrust.paragraph_license_recovery import seen_function,report_for
from raed_agritrust.paragraph_cpt import open_state,deduplicate
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.data_pipeline.contract import text_hash
from raed_agritrust.data_pipeline.store import Store


class VersionedTrainingTermsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        pages=[]
        for label,url in {**terms.URLS,'ai-guidance':terms.AI}.items():
            if label=='CC-BY-2.0':text='to reproduce the work; to create and reproduce derivative works; give the original author credit; title of the work'
            elif label.startswith('CC-BY'):text='to reproduce the work; to create and reproduce '+('adaptations'if label=='CC-BY-3.0'else'derivative works')+'; name of the original author; title of the work'
            elif label=='CC0-1.0':text='waives, abandons, and surrenders; public license fallback; no trademark or patent rights'
            else:text='all cc licenses require attribution; for ai model training'
            p=self.root/(label+'.html');p.write_text('<p>'+text+'</p>');pages.append(dict(label=label,url=url,**binding(self.root,p)))
        self.e=dict(schema_version=terms.VERSION,human_review_performed=False,pages=pages,licenses={p['label']:dict(legal=p,local_purposes=['download','index','train'],other_purposes='unknown')for p in pages if p['label']!='ai-guidance'})

    def run_check(self):
        p=self.root/'terms.json';dump(p,self.e);return terms.check(self.root,binding(self.root,p))

    def test_all_exact_versions_pass_and_other_purposes_stay_unknown(self):
        e=self.run_check();self.assertEqual(len(e['licenses']),4)
        self.assertTrue(all(r['other_purposes']=='unknown'for r in e['licenses'].values()))

    def test_nc_ported_or_renamed_version_does_not_inherit_a_grant(self):
        self.e['pages'][0]['url']='https://creativecommons.org/licenses/by-nc/2.0/legalcode.en'
        with self.assertRaisesRegex(ValueError,'official terms'):self.run_check()

    def test_rebound_terms_without_actual_attribution_text_refuse(self):
        p=self.root/'CC-BY-2.0.html';p.write_text('<p>to reproduce the work; to create and reproduce derivative works</p>')
        replacement=dict(label='CC-BY-2.0',url=terms.URLS['CC-BY-2.0'],**binding(self.root,p));self.e['pages'][0]=replacement;self.e['licenses']['CC-BY-2.0']['legal']=replacement
        with self.assertRaisesRegex(ValueError,'attribution'):self.run_check()

    def test_external_teacher_cannot_be_enabled_by_rebinding_the_config(self):
        self.e['licenses']['CC-BY-3.0']['other_purposes']='yes'
        with self.assertRaisesRegex(ValueError,'broadened'):self.run_check()

    def test_modified_cached_page_and_false_human_identity_refuse(self):
        (self.root/'ai-guidance.html').write_text('changed')
        with self.assertRaises(ValueError):self.run_check()
        self.e['human_review_performed']=True
        with self.assertRaisesRegex(ValueError,'scope'):self.run_check()


class RecoveryDedupTests(unittest.TestCase):
    def test_recovered_duplicate_links_to_retained_rows_without_changing_numeric_variants(self):
        with tempfile.TemporaryDirectory()as tmp:
            db=open_state(Path(tmp)/'state.sqlite');db.execute('INSERT INTO seen VALUES(?,?)',(text_hash('Wheat yield was 10 units.'),'retained'))
            rows=[dict(chunk_id='same',text='Wheat yield was 10 units.'),dict(chunk_id='new',text='Wheat yield was 20 units.')]
            decision=dict(paragraphs=[dict(chunk_id=r['chunk_id'],status='accepted_auto',reasons=[])for r in rows])
            kept=deduplicate(rows,decision,seen_function(db));self.assertEqual([r['chunk_id']for r in kept],['new']);self.assertEqual(decision['paragraphs'][0]['canonical_chunk_id'],'retained');db.close()


if __name__=='__main__':unittest.main()
