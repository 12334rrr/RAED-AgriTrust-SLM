"""Math mask uses raw markup and excludes overlapping windows before serving."""
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from raed_agritrust.data_pipeline import jats
from raed_agritrust.data_pipeline.contract import file_hash,text_hash
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.source_math import parent_findings,overlap_findings,apply_mask,VERSION,POINTERS
from raed_agritrust.reference_math import retained_row


class SourceMathTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
        self.raw=self.root/'source.xml'
        self.raw.write_text('<article><front><article-meta><article-id pub-id-type="pmc">1</article-id><title-group><article-title>Wheat study</article-title></title-group></article-meta></front><body><p>A rate of 10<sup>4</sup> was reported.</p><p>Water is H<sub>2</sub>O in this source.</p></body></article>')
        content,md,_,original=jats.content(jats.read(self.raw))
        self.parent=dict(upstream_locator=dict(path='source.xml',type='jats_xml'),source_hash=file_hash(self.raw),content=content,metadata=md,original_text_hash=text_hash(original))

    def test_raw_power_paragraph_flags_overlap_but_preserves_neighbor(self):
        findings,ref=parent_findings(self.root,self.parent); self.assertEqual(len(findings),1)
        a,b=(findings[0]['position'][k] for k in ('char_start','char_end'))
        self.assertTrue(overlap_findings(dict(char_start=a-2,char_end=a+1),findings))
        self.assertFalse(overlap_findings(dict(char_start=b,char_end=b+5),findings))
        self.assertEqual(ref['sha256'],self.parent['source_hash'])

    def test_changed_source_and_changed_frozen_positions_refuse(self):
        self.parent['metadata']['source_positions'][1]['char_start']+=1
        with self.assertRaisesRegex(ValueError,'positions differ'):parent_findings(self.root,self.parent)
        self.raw.write_text(self.raw.read_text().replace('10<sup>4','10<sup>5'))
        with self.assertRaises(ValueError):parent_findings(self.root,self.parent)

    def test_article_title_math_propagates_through_attribution_to_all_windows(self):
        self.raw.write_text(self.raw.read_text().replace('Wheat study','Wheat 10<sup>4</sup> study'))
        content,md,_,original=jats.content(jats.read(self.raw))
        self.parent.update(content=content,metadata=md,source_hash=file_hash(self.raw),original_text_hash=text_hash(original))
        findings,_=parent_findings(self.root,self.parent); last=md['source_positions'][-1]
        got=overlap_findings(dict(char_start=last['char_start'],char_end=last['char_end']),findings)
        self.assertEqual(len(got),1);self.assertEqual(got[0]['exposure'],'source_title_attribution')

    def mask(self, foreign=False):
        p=self.root/'data/manifests';p.mkdir(parents=True)
        refs=[]
        for name in POINTERS:
            dump(p/name,{}); refs.append(binding(self.root,p/name))
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.executescript('CREATE TABLE source(cid,pkey,row_sha,length);INSERT INTO source VALUES("safe","parent","sha1",7),("risk","parent","sha2",100);CREATE TEMP VIEW selected AS SELECT * FROM source;')
        (self.root/'review').mkdir()
        flags=sqlite3.connect(self.root/'review/flags.sqlite');flags.execute('CREATE TABLE flags(cid,pkey,row_sha,decision_sha)');flags.execute('INSERT INTO flags VALUES(?,?,?,?)',('foreign' if foreign else 'risk','parent','sha2','d'));flags.commit();flags.close()
        dump(self.root/'manifest.json',dict(schema_version=VERSION,selection_sha256='selection',source_snapshot='snapshot',inputs=refs,outputs=[binding(self.root,self.root/'review/flags.sqlite')]))
        return SimpleNamespace(root=self.root,db=db,m=dict(selection_sha256='selection',output_id='snapshot'),allowed={0:{'risk','safe'}}),binding(self.root,self.root/'manifest.json')

    def test_mask_recomputes_population_length_and_context_members(self):
        view,ref=self.mask();apply_mask(view,ref)
        self.assertEqual((view.n,view.total_length),(1,7));self.assertEqual(view.allowed,{})
        self.assertEqual(view.db.execute('SELECT cid FROM selected WHERE pkey="parent"').fetchall(),[('safe',)])

    def test_review_scope_and_foreign_member_fail_closed(self):
        view,ref=self.mask();apply_mask(view,ref,True);self.assertEqual(view.db.execute('SELECT cid FROM selected').fetchall(),[('risk',)])
        # Mutating the flag membership, even with a fresh manifest hash, refuses.
        db=sqlite3.connect(self.root/'review/flags.sqlite');db.execute('UPDATE flags SET cid="foreign"');db.commit();db.close()
        m=json.loads((self.root/'manifest.json').read_text());m['outputs']=[binding(self.root,self.root/'review/flags.sqlite')];dump(self.root/'manifest.json',m)
        # Use a fresh connection to avoid retaining the old attached database.
        view.db.close();view.db=sqlite3.connect(':memory:');self.addCleanup(view.db.close)
        view.db.executescript('CREATE TABLE source(cid,pkey,row_sha,length);INSERT INTO source VALUES("safe","parent","sha1",7);CREATE TEMP VIEW selected AS SELECT * FROM source;')
        with self.assertRaisesRegex(ValueError,'foreign math'):apply_mask(view,binding(self.root,self.root/'manifest.json'))

    def test_refinement_preserves_prior_purpose_and_safety_evidence(self):
        row=dict(text='Wheat is grown here.',local_reference=dict(purposes=dict(train=dict(eligible=False)),expanded_safety_scope=dict(version='prior')))
        changed=retained_row(row)
        self.assertEqual(changed['text'],row['text']);self.assertFalse(changed['local_reference']['purposes']['train']['eligible'])
        self.assertEqual(changed['local_reference']['expanded_safety_scope'],row['local_reference']['expanded_safety_scope'])
        self.assertNotIn('math_scope',row['local_reference'])

    def test_actual_index_search_and_parent_context_cannot_bypass_mask(self):
        from tests.test_source_integrity import SourceIntegrityTests
        from raed_agritrust.source_integrity import IntegrityView
        helper=SourceIntegrityTests();self.addCleanup(helper.doCleanups)
        f,m,base,dest,rr,tr,ir,original,qa=helper.fixture(False)
        pointers=f.root/'data/manifests';pointers.mkdir(parents=True,exist_ok=True);refs=[]
        for name,ref in zip(POINTERS,[{},rr,tr,ir]):
            dump(pointers/name,dict(manifest=ref));refs.append(binding(f.root,pointers/name))
        flags=dest/'math-flags';flags.mkdir();db=sqlite3.connect(flags/'flags.sqlite')
        db.execute('CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey,row_sha,decision_sha)');db.execute('INSERT INTO flags VALUES(?,?,?,?)',(*original,'decision'));db.commit();db.close()
        dump(flags/'manifest.json',dict(schema_version=VERSION,source_snapshot=m['output_id'],selection_sha256=m['selection_sha256'],inputs=refs,outputs=[binding(f.root,flags/'flags.sqlite')]))
        view=IntegrityView(f.root,m,base,rr,tr,ir);self.addCleanup(view.close)
        self.assertTrue(view.search('wheat'));self.assertTrue(view.allowed)
        apply_mask(view,binding(f.root,flags/'manifest.json'))
        self.assertEqual(view.search('wheat'),[]);self.assertEqual(view.page(0,20),([],None))
        for method in (view.get,view.context):
            with self.assertRaises(ValueError):method(original[0])
        review=IntegrityView(f.root,m,base,rr,tr,ir);self.addCleanup(review.close)
        apply_mask(review,binding(f.root,flags/'manifest.json'),review=True)
        self.assertTrue(review.search('wheat'));self.assertEqual(review.context(original[0])['chunk_ids'],[original[0]])
        with self.assertRaises(ValueError):review.get(qa[0])


if __name__=='__main__':unittest.main()
