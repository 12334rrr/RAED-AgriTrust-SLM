"""Real gates and original-coordinate regressions; all records are fixtures."""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.knowledge_quality import safety_findings,semantic_review,calibration_check,CRITERIA,machine_reasons,error_statistics
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.contract import digest,text_hash


class QualityEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        text='农业机械用于农业生产中的耕作和管理。'
        self.row=dict(chunk_id='c',text=text,text_sha256=text_hash(text),language='zh',split='train',source_family='f',source_hash='h',upstream_locator=dict(path='raw'),rights_decision_ref='permission')
        self.protocol=dict(schema_version='r1-quality-evidence-v1',criteria=list(CRITERIA),as_of='2026-11-04')

    def test_traditional_and_clinical_signals_keep_original_positions(self):
        s='前言：農藥與殺蟲劑；甲醛；小麦过敏。'
        got=safety_findings(s)
        self.assertTrue(any(x['surface']=='農藥'for x in got));self.assertTrue(any(x['surface']=='甲醛'for x in got))
        for x in got:self.assertEqual(s[x['start']:x['end']],x['surface'])
        self.assertFalse(safety_findings('农业机械用于耕作。'))

    def review(self):
        return dict(chunk_id='c',text_sha256=self.row['text_sha256'],protocol_sha256=digest(self.protocol),reviewer='real-quality-reviewer-fixture',method='human_quality_review',decision='accept',reviewed_at=datetime.now(timezone.utc).isoformat(),criteria={k:dict(decision='passed',basis='Fixture substantive review for '+k,evidence_spans=[dict(start=0,end=len(self.row['text']),surface=self.row['text'])])for k in CRITERIA})

    def people(self):
        p=self.root/'controlled-authority';p.write_text('TEST FIXTURE authorization and independent identity only; not a real project reviewer')
        ref=binding(self.root,p)
        return {'real-quality-reviewer-fixture':dict(role='data_quality_reviewer',human_review_performed=True,authorization_evidence=ref,independent_identity_ref=ref)}

    def test_low_risk_does_not_mandate_domain_expert(self):
        self.assertEqual(semantic_review(self.row,self.review(),self.protocol,self.people(),self.root),[])

    def test_uncalibrated_ai_and_empty_review_do_not_release(self):
        self.assertIn('semantic_quality_not_reviewed',semantic_review(self.row,None,self.protocol,{},self.root))
        r=self.review();r['method']='model_assisted_uncalibrated';r['reviewer']='AI'
        self.assertEqual(semantic_review(self.row,r,self.protocol,{},self.root),['semantic_review_uncalibrated'])

    def test_missing_authority_or_changed_criterion_quote_refuses(self):
        self.assertIn('quality_reviewer_authority_missing',semantic_review(self.row,self.review(),self.protocol,{},self.root))
        r=self.review();r['criteria']['conditions_and_roles']['evidence_spans'][0]['surface']='untrue quote'
        with self.assertRaises(ValueError):semantic_review(self.row,r,self.protocol,self.people(),self.root)

    def test_one_unreviewed_criterion_and_future_timestamp_refuse(self):
        r=self.review();r['criteria']['timeliness']['decision']='not_measured'
        self.assertIn('quality_pending:timeliness',semantic_review(self.row,r,self.protocol,self.people(),self.root))
        r['reviewed_at']='2999-01-01T00:00:00+00:00'
        self.assertIn('quality_review_timestamp_invalid',semantic_review(self.row,r,self.protocol,self.people(),self.root))

    def test_permission_not_a_saved_yes_and_heldout_not_production(self):
        result=machine_reasons(self.row,None,None,{'f'},'2026-11-04')[0]
        self.assertIn('effective_source_permission_unresolved',result);self.assertIn('not_production_index_family',result)

    def test_zero_denominator_is_not_zero_error(self):
        self.assertIsNone(error_statistics(0,0)['error_rate']);self.assertIsNone(error_statistics(0,0)['confidence_interval'])
        s=error_statistics(0,20);self.assertEqual(s['error_rate'],0);self.assertGreater(s['confidence_interval'][1],.15)

    def calibration(self, wrong=0, strata='cohort'):
        self.protocol.update(calibration_min_examples=20,calibration_max_error_rate=.05)
        people=self.people();who=deepcopy(people['real-quality-reviewer-fixture']);who['role']='calibrated_automated_reviewer';people['auto']=who
        corpus=[];gold=[];predictions=[]
        for i in range(20):
            c=dict(self.row,chunk_id=str(i),consolidation_source_run=strata);corpus.append(c)
            g=self.review();g['chunk_id']=str(i);gold.append(g)
            predictions.append(dict(chunk_id=str(i),reviewer='auto',protocol_sha256=digest(self.protocol),text_sha256=c['text_sha256'],criteria={k:('failed'if i<wrong and k=='timeliness'else'passed')for k in CRITERIA}))
        refs={}
        for name,items in [('corpus',corpus),('judgments',gold),('predictions',predictions)]:
            p=self.root/(name+'.jsonl');p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n'for r in items));refs[name]=binding(self.root,p)
        p=self.root/'gold-manifest.json';p.write_text(json.dumps(dict(synthetic=False,protocol_sha256=digest(self.protocol),corpus=refs['corpus'],judgments=refs['judgments'])))
        cal=dict(schema_version='r1-quality-calibration-v1',reviewer='auto',protocol_sha256=digest(self.protocol),independent_gold_manifest=binding(self.root,p),scope_cohorts=['cohort'],languages=['zh'],observations=error_statistics(wrong,20),**refs)
        p=self.root/'calibration.json';p.write_text(json.dumps(cal));people['auto']['calibration_evidence']=binding(self.root,p)
        return people,cal

    def test_actual_independent_calibration_allows_automation_but_error_fails(self):
        row=dict(self.row,consolidation_source_run='cohort');people,_=self.calibration()
        self.assertEqual(calibration_check(row,'auto',self.protocol,people,self.root),[])
        review=self.review();review.update(reviewer='auto',method='calibrated_automated_quality_review')
        self.assertEqual(semantic_review(row,review,self.protocol,people,self.root),[])
        people,_=self.calibration(wrong=2)
        self.assertIn('quality_calibration_error_rate_failed',calibration_check(row,'auto',self.protocol,people,self.root))

    def test_calibration_recomputes_errors_and_rejects_unrepresented_scope(self):
        row=dict(self.row,consolidation_source_run='cohort');people,cal=self.calibration(wrong=2)
        cal['observations']=error_statistics(0,20);p=self.root/'calibration.json';p.write_text(json.dumps(cal));people['auto']['calibration_evidence']=binding(self.root,p)
        with self.assertRaisesRegex(ValueError,'actual labels'):calibration_check(row,'auto',self.protocol,people,self.root)
        people,_=self.calibration(strata='another-cohort')
        self.assertIn('quality_calibration_sample_outside_declared_scope',calibration_check(row,'auto',self.protocol,people,self.root))


if __name__=='__main__':unittest.main()
