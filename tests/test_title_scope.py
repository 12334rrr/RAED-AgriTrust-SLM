import json,sqlite3,unittest
from contextlib import closing
from pathlib import Path
from raed_agritrust.title_scope import TitlePolicy,VERSION
from raed_agritrust.topic_view import TopicView
from raed_agritrust.data_completion import binding,dump
from tests import test_evidence_roles as role_fixtures


class TitleScopeTests(unittest.TestCase):
    def setUp(self):
        self.config=json.loads((Path(__file__).resolve().parents[1]/'configs/data-quality/title-scope-v2.json').read_text());self.policy=TitlePolicy(self.config)

    def review(self,title):return self.policy.review({'content':{'title':title}})

    def test_explicit_clinical_food_trial_is_reviewed_not_called_agronomy(self):
        r=self.review('Nuts as a replacement for carbohydrates in the diabetic diet: a randomized controlled trial')
        self.assertTrue(r['provisional_default_query_block']);self.assertEqual(r['status'],'clinical_food_title_review');self.assertFalse(r['formal_R1'])

    def test_veterinary_safety_and_industrial_interfaces_are_not_blanket_removed(self):
        for title in ['Liver disease in dairy cattle','A randomized controlled trial of bovine liver disease','Pesticide exposure and cancer in human patients','Chemical plant wastewater used for rice irrigation']:
            with self.subTest(title=title):self.assertFalse(self.review(title)['provisional_default_query_block'])

    def test_observed_farm_and_food_safety_interfaces_are_preserved(self):
        for title in ['Inspections of radiocesium concentration levels in rice after a nuclear power plant accident','Transmission of parasites from wastewater treatment plant to downstream vegetable farms','Decision making of turmeric farm women during COVID-19','COVID-19 and food insecurity among children']:
            with self.subTest(title=title):self.assertFalse(self.review(title)['provisional_default_query_block'])

    def test_homonym_plant_is_reviewed_without_claiming_body_irrelevance(self):
        r=self.review('Lupeni Coal Washing Plant');self.assertTrue(r['provisional_default_query_block']);self.assertEqual(r['agricultural_relevance'],'not_measured')

    def test_unknown_language_or_absent_cues_not_an_irrelevance_verdict(self):
        for title in ['Исследование полевых условий','Human-mediated seed dispersal',None]:
            r=self.review(title);self.assertFalse(r['provisional_default_query_block']);self.assertEqual(r['agricultural_relevance'],'not_measured')

    def test_evidence_offsets_replay_original_title_not_nfkc(self):
        title='２０２５年人群糖尿病与临床试验';r=self.review(title)
        for values in r['evidence'].values():
            for hit in values:self.assertEqual(title[slice(*hit['title_span'])],hit['surface'])
        self.assertTrue(r['provisional_default_query_block'])

    def fixture(self):
        helper=role_fixtures.EvidenceRoleTests();self.addCleanup(helper.doCleanups);f,m,base,dest,role_ref=helper.fixture()
        path=dest/'topics.sqlite'
        with closing(sqlite3.connect(base/'selection.sqlite')) as source,closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE topics(pkey TEXT PRIMARY KEY,blocked INTEGER)')
            for pkey, in source.execute('SELECT DISTINCT pkey FROM selected'):db.execute('INSERT INTO topics VALUES(?,1)',(pkey,))
            db.commit()
        tm=dict(schema_version=VERSION,active_snapshot=m['output_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],role_manifest=role_ref,outputs=[binding(f.root,path)])
        dump(dest/'topic-manifest.json',tm);return f,m,base,dest,role_ref,binding(f.root,dest/'topic-manifest.json')

    def test_topic_gate_precedes_membership_search_and_context(self):
        f,m,base,dest,role_ref,topic_ref=self.fixture();view=TopicView(f.root,m,base,role_ref,topic_ref);self.addCleanup(view.close)
        self.assertEqual(view.n,0);self.assertEqual(view.search('wheat'),[]);self.assertEqual(view.page(0,20),([],None))
        with self.assertRaises(ValueError):view.context(f.rows[-2]['chunk_id'])
        review=TopicView(f.root,m,base,role_ref,topic_ref,'topic_review');self.addCleanup(review.close)
        self.assertEqual(review.n,1);self.assertTrue(review.search('wheat'))
        with self.assertRaises(ValueError):review.get(f.rows[-1]['chunk_id'])

    def test_mismatch_and_incomplete_title_review_fail_closed(self):
        f,m,base,dest,role_ref,topic_ref=self.fixture()
        with self.assertRaises(ValueError):TopicView(f.root,dict(m,corpus_sha256='0'*64),base,role_ref,topic_ref)
        with closing(sqlite3.connect(dest/'topics.sqlite'))as db:db.execute('DELETE FROM topics');db.commit()
        tm=json.loads((dest/'topic-manifest.json').read_text());tm['outputs']=[binding(f.root,dest/'topics.sqlite')];dump(dest/'topic-manifest.json',tm)
        with self.assertRaisesRegex(ValueError,'coverage incomplete'):TopicView(f.root,m,base,role_ref,binding(f.root,dest/'topic-manifest.json'))
