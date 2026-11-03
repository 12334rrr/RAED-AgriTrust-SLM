import json,sqlite3,unittest
from pathlib import Path
from contextlib import closing
from raed_agritrust.source_integrity import IntegrityPolicy,IntegrityView,VERSION
from raed_agritrust.data_completion import binding,dump
from tests import test_title_scope as title_fixtures
from scripts.audit_source_integrity import source_numeric_map


class SourceIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.policy=IntegrityPolicy(json.loads((Path(__file__).resolve().parents[1]/'configs/data-quality/source-integrity-v1.json').read_text()))

    def test_observed_source_numbers_have_exact_offsets_and_no_replacement(self):
        text='产值6(X)万元，耕地面积巧8.95公顷。';hits=self.policy.findings(text,True)
        self.assertEqual(len(hits),2)
        for hit in hits:self.assertEqual(text[slice(*hit['chunk_span'])],hit['surface']);self.assertNotIn('replacement',hit)
        self.assertEqual(self.policy.findings(text,False),[])

    def test_technical_formulae_and_valid_short_sentences_are_preserved(self):
        for text in ('f(X)=6(X) + 2; N2O and NH4+','ISO 9001:2015','2007年耕地面积18.95公顷。','Wheat yield did not change significantly.'):
            self.assertEqual(self.policy.findings(text,True),[])

    def test_only_whole_publication_declarations_and_links_match(self):
        for text,reason in [('Conflict of Interest\n\nNone declared.','publication_declaration_only'),('Sci. Rep.\n6, 27226; doi: 10.1038/srep27226 (2016).','citation_or_link_only')]:
            hits=self.policy.findings(text,False);self.assertEqual(hits[0]['reason'],reason);self.assertEqual(hits[0]['surface'],text)
        self.assertEqual(self.policy.findings('Conflict of interest affects crop science.',False),[])

    def test_raw_wikitext_offsets_are_not_parsed_offsets(self):
        source='{{x}}产值6(X)万元';parsed={'segments':[dict(node_kind='Template',source_start=0,source_end=5,text='[未展开模板：x]'),dict(node_kind='Text',source_start=5,source_end=len(source),text=source[5:])]};text=''.join(s['text']for s in parsed['segments']);a=text.index('6(X)');r=source_numeric_map(parsed,source,a,a+4,'6(X)')
        self.assertNotEqual(r['source_span'],[a,a+4]);self.assertEqual(source[slice(*r['source_span'])],'6(X)')
        parsed['segments'][1]['node_kind']='Tag'
        with self.assertRaises(ValueError):source_numeric_map(parsed,source,a,a+4,'6(X)')

    def fixture(self,flag=True):
        helper=title_fixtures.TitleScopeTests();self.addCleanup(helper.doCleanups);f,m,base,dest,role_ref,topic_ref=helper.fixture()
        with closing(sqlite3.connect(dest/'topics.sqlite'))as db:db.execute('UPDATE topics SET blocked=0');db.commit()
        tp=json.loads((dest/'topic-manifest.json').read_text());tp['outputs']=[binding(f.root,dest/'topics.sqlite')];dump(dest/'topic-manifest.json',tp);topic_ref=binding(f.root,dest/'topic-manifest.json')
        with closing(sqlite3.connect(base/'selection.sqlite'))as db:rows=db.execute('SELECT cid,pkey,row_sha FROM selected ORDER BY ordinal').fetchall()
        original=rows[-2]
        with closing(sqlite3.connect(dest/'flags.sqlite'))as db:
            db.execute('CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey TEXT,row_sha TEXT,decision_sha TEXT)')
            if flag:db.execute('INSERT INTO flags VALUES(?,?,?,?)',(*original,'test'))
            db.commit()
        im=dict(schema_version=VERSION,active_snapshot=m['output_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],role_manifest=role_ref,topic_manifest=topic_ref,outputs=[binding(f.root,dest/'flags.sqlite')]);dump(dest/'integrity-manifest.json',im)
        return f,m,base,dest,role_ref,topic_ref,binding(f.root,dest/'integrity-manifest.json'),original,rows[-1]

    def test_chunk_gate_blocks_get_context_search_and_page_but_preserves_review(self):
        f,m,base,dest,rr,tr,ir,original,qa=self.fixture();v=IntegrityView(f.root,m,base,rr,tr,ir);self.addCleanup(v.close)
        self.assertEqual(v.n,0);self.assertEqual(v.search('wheat'),[]);self.assertEqual(v.page(0,20),([],None))
        for method in (v.get,v.context):
            with self.assertRaises(ValueError):method(original[0])
        review=IntegrityView(f.root,m,base,rr,tr,ir,'integrity_review');self.addCleanup(review.close);self.assertEqual(review.n,1);self.assertEqual(review.get(original[0])['chunk_id'],original[0]);self.assertTrue(review.search('wheat'))
        with self.assertRaises(ValueError):review.get(qa[0])

    def test_empty_flag_set_preserves_title_scope_and_empty_review(self):
        f,m,base,dest,rr,tr,ir,original,qa=self.fixture(False);v=IntegrityView(f.root,m,base,rr,tr,ir);self.addCleanup(v.close);self.assertEqual(v.n,1);self.assertTrue(v.search('wheat'))
        review=IntegrityView(f.root,m,base,rr,tr,ir,'integrity_review');self.addCleanup(review.close);self.assertEqual(review.n,0);self.assertEqual(review.search('wheat'),[])

    def test_drift_and_foreign_flags_fail_closed(self):
        f,m,base,dest,rr,tr,ir,original,qa=self.fixture()
        with self.assertRaises(ValueError):IntegrityView(f.root,dict(m,selection_sha256='0'*64),base,rr,tr,ir)
        with closing(sqlite3.connect(dest/'flags.sqlite'))as db:db.execute('INSERT INTO flags VALUES(?,?,?,?)',(*qa,'foreign'));db.commit()
        im=json.loads((dest/'integrity-manifest.json').read_text());im['outputs']=[binding(f.root,dest/'flags.sqlite')];dump(dest/'integrity-manifest.json',im)
        with self.assertRaisesRegex(ValueError,'foreign or changed'):IntegrityView(f.root,m,base,rr,tr,binding(f.root,dest/'integrity-manifest.json'))

    def test_valid_id_with_changed_row_signature_still_fails(self):
        f,m,base,dest,rr,tr,ir,original,qa=self.fixture()
        with closing(sqlite3.connect(dest/'flags.sqlite'))as db:db.execute('UPDATE flags SET row_sha=?',('0'*64,));db.commit()
        im=json.loads((dest/'integrity-manifest.json').read_text());im['outputs']=[binding(f.root,dest/'flags.sqlite')];dump(dest/'integrity-manifest.json',im)
        with self.assertRaisesRegex(ValueError,'foreign or changed'):IntegrityView(f.root,m,base,rr,tr,binding(f.root,dest/'integrity-manifest.json'))
