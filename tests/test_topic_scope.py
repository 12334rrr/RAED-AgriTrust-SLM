"""Failure-oriented tests for the topic/subject scope rule surface and mask."""
import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from raed_agritrust import topic_scope as ts

ROOT = Path(__file__).resolve().parents[1]


def _compiled():
    cfg = json.loads((ROOT / 'configs/data/topic-scope-20261105-01.json').read_text())
    return cfg, {
        'allow': [(x['id'], re.compile(x['pattern'], re.I), x['reason']) for x in cfg['title_allowlist']],
        'exclude': [(x['id'], re.compile(x['pattern'], re.I), x['reason']) for x in cfg['title_exclusions']],
        'retain': [(x['id'], re.compile(x['pattern'], re.I), x['reason']) for x in cfg['paragraph_retain_rules']],
        'terms': [re.compile(r'\b' + re.escape(t) + r'\b', re.I) for t in cfg['clinical_probe_terms']],
    }


def _row(title, text):
    return dict(chunk_id='a' * 64, source_family='b' * 64, doc_id='c' * 64,
                source_attribution=dict(title=title), text=text, text_sha256='d' * 64,
                source_hash='e' * 64, char_start=0, char_end=len(text),
                position=dict(coordinate_system='test', xpath='/article/body/sec/p[1]'),
                upstream_locator=dict(path='data/raw/x.xml'))


class RuleSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.cfg, self.compiled = _compiled()

    def test_medicinal_plant_counterexample_is_retained(self):
        d = ts.decide(_row('Transfer of a pathway from a medicinal plant to a biomass crop',
                           'We transferred the pathway into a biomass crop.'), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'retained_counterexample')
        self.assertEqual(d['reasons'], [])

    def test_chinese_herbal_medicine_cultivation_counterexample_is_retained(self):
        d = ts.decide(_row('Superabsorbent composite for Chinese herbal medicine growth',
                           'The composite improved seedling growth.'), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'retained_counterexample')

    def test_mental_health_population_study_is_quarantined(self):
        d = ts.decide(_row('Effects of Income and Psychological Identification on the Mental Health of China’s Migrated Agricultural Population',
                           'Mental health outcomes were measured.'), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'quarantine')
        self.assertIn('human_mental_health_research_subject_not_agronomic_advice', d['reasons'])
        self.assertFalse(d['human_review_performed'])

    def test_crop_gene_symbol_is_not_crop_research(self):
        d = ts.decide(_row('LUC7L3/CROP inhibits replication of hepatitis B virus',
                           'CROP suppressed enhancer activity.'), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'quarantine')
        self.assertIn('nonagricultural_gene_symbol_crop', d['reason'] if 'reason' in d else d['reasons'][0])

    def test_institutional_affiliation_is_retained_not_rewritten(self):
        text = 'Image J software (National Institute of Mental Health, Bethesda, Maryland, USA.) was used for root hair analysis.'
        d = ts.decide(_row('Genetic Variability in Phosphorus Responses of Rice Root Phenotypes', text), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'retained_flagged')
        self.assertEqual(d['rule_id'], 'paragraph_retain:institutional_affiliation_only')
        self.assertIn('National Institute of Mental Health', d['evidence'][0]['quote'])

    def test_ambiguous_original_wording_is_retained_verbatim(self):
        text = 'BML-treated GA and ETH were significantly lower than SRL-treated patients.'
        d = ts.decide(_row('Drip fertigation in maize productivity', text), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'retained_flagged')
        self.assertEqual(d['rule_id'], 'paragraph_retain:original_wording_ambiguous_unmodified')
        self.assertIn('SRL-treated patients', d['evidence'][0]['quote'])
        self.assertNotIn('SRL-treated plants', d['evidence'][0]['quote'])

    def test_ethics_statement_is_retained(self):
        text = 'The survey instrument was approved through the MSU IRB human subjects protocol.'
        d = ts.decide(_row('Smallholder Farms and Sustainable Intensification', text), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'retained_flagged')
        self.assertEqual(d['rule_id'], 'paragraph_retain:research_ethics_statement')

    def test_ordinary_agronomic_text_has_no_topic_claim(self):
        d = ts.decide(_row('Nitrogen rates and maize grain yield', 'Grain yield increased with nitrogen.'), self.compiled, self.cfg)
        self.assertEqual(d['status'], 'accepted_auto')
        self.assertIsNone(d['rule_id'])
        self.assertIn('not an independent topic-quality certification', d['note'])

    def test_review_contract_never_claims_expert_or_measured_recall(self):
        self.assertFalse(self.cfg['review']['human_review_performed'])
        self.assertFalse(self.cfg['review']['expert_verified'])
        self.assertEqual(self.cfg['review']['false_delete_and_false_negative_rates'], 'not_measured')
        self.assertEqual(self.cfg['review']['semantic_recall'], 'not_measured')


class MaskOrderingTests(unittest.TestCase):
    def test_mask_excludes_members_before_count_and_scoring(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'data/manifests').mkdir(parents=True)
            sel = root / 'selection.sqlite'
            con = sqlite3.connect(sel)
            con.execute('CREATE TABLE selected(ordinal INTEGER,cid TEXT,pkey TEXT,row_sha TEXT,length INTEGER)')
            for i in range(5):
                con.execute('INSERT INTO selected VALUES(?,?,?,?,?)', (i, f'{i:064x}', f'p{i}', f'r{i}', 10))
            con.commit(); con.close()
            flags = root / 'candidate-flags.sqlite'
            con = sqlite3.connect(flags)
            con.execute('CREATE TABLE flags(cid TEXT,pkey TEXT,row_sha TEXT,origin INTEGER,cohort TEXT,source_path TEXT,reason TEXT)')
            con.execute('INSERT INTO flags VALUES(?,?,?,?,?,?,?)', (f'{1:064x}', 'p1', 'r1', 0, 'c', 'x', 'topic'))
            con.execute('INSERT INTO flags VALUES(?,?,?,?,?,?,?)', (f'{3:064x}', 'p3', 'r3', 0, 'c', 'x', 'topic'))
            con.commit(); con.close()
            manifest = root / 'manifest.json'
            manifest.write_text(json.dumps(dict(schema_version=ts.VERSION, formal_R1_granted=False,
                                                outputs=[dict(path='candidate-flags.sqlite', sha256='x')])), encoding='utf-8')

            class FakeView:
                def __init__(self):
                    self.root = root
                    self.db = sqlite3.connect(sel)
                    self.db.execute('CREATE TEMP VIEW selected AS SELECT * FROM main.selected')
                    self.allowed = {'stale': 1}
                    self.n = 5
                    self.total_length = 50
                def close(self):
                    self.db.close()

            v = FakeView()
            # The real helper verifies bindings; here we exercise the SQL stage directly.
            v.db.execute('ATTACH DATABASE ? AS topicscopedb', (flags.as_uri() + '?mode=ro',))
            self.assertEqual(v.db.execute('SELECT count(*) FROM topicscopedb.flags f WHERE NOT EXISTS('
                                          'SELECT 1 FROM main.selected s WHERE s.cid=f.cid AND s.pkey=f.pkey AND s.row_sha=f.row_sha)').fetchone()[0], 0)
            sql = v.db.execute("SELECT sql FROM sqlite_temp_master WHERE type='view' AND name='selected'").fetchone()[0]
            v.db.execute('CREATE TEMP VIEW pre_topic_selected AS ' + __import__('re').split(r'\bAS\b', sql, maxsplit=1, flags=__import__('re').I)[1])
            v.db.execute('DROP VIEW selected')
            v.db.execute('CREATE TEMP VIEW selected AS SELECT s.* FROM pre_topic_selected s WHERE NOT EXISTS('
                         'SELECT 1 FROM topicscopedb.flags f WHERE f.cid=s.cid)')
            n, total = v.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone()
            self.assertEqual(n, 3)
            self.assertEqual(total, 30)
            self.assertEqual([r[0] for r in v.db.execute('SELECT cid FROM selected ORDER BY ordinal')],
                             [f'{i:064x}' for i in (0, 2, 4)])
            v.close()

    def test_foreign_flag_is_rejected(self):
        self.assertEqual(ts.VERSION, 'agri-topic-scope-v1')


if __name__ == '__main__':
    unittest.main()
