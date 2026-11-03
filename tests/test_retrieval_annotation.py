import json,sqlite3,tempfile,unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from raed_agritrust import retrieval_annotation_reviews as review_module
from raed_agritrust.consultation_queries import validate_queries,query_signature
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.retrieval_annotation_pool import item_signature
from raed_agritrust.retrieval_annotation_reviews import import_reviews
from raed_agritrust.retrieval_annotation_scope import AnnotationView,VERSION
from raed_agritrust import evidence_roles,title_scope,source_integrity
from tests import test_selection_view as fixtures
from scripts import build_r4_evalset
from scripts import build_r4_test_candidates_v3 as stricter


class QueryCandidateTests(unittest.TestCase):
    def query(self):
        return dict(query_id='q',question='How can wheat water stress be checked?',query_family='qf',split='test',language='en',pesticide_safety=False,answerable=None,expert_review_status='none')

    def test_pending_answerability_and_signature_are_preserved(self):
        q=self.query();validate_queries([q]);f=dict(q,query_sha256=query_signature(q),independence_status='pending',answerability_status='pending')
        self.assertEqual(query_signature(q),query_signature(f))
        with self.assertRaises(ValueError):validate_queries([f])

    def test_duplicates_cross_split_families_and_fabricated_gold_fail(self):
        q=self.query()
        for other in (q,dict(q,query_id='q2',question='How should maize moisture be assessed?',split='dev'),dict(q,answerable=False),dict(q,expert_review_status='expert_verified')):
            with self.subTest(other=other),self.assertRaises(ValueError):validate_queries([q,other])

    def test_r4_actual_source_split_and_rights_required(self):
        for row in ({'split':'train','rights_decision_ref':'r'},{'split':'dev','rights_decision_ref':'r'},{'split':'test'},{'split':'test','rights_decision_ref':'r','origin_record_type':'qa'}):
            with self.assertRaises(ValueError):build_r4_evalset.require_test_source(row)
        build_r4_evalset.require_test_source({'split':'test','rights_decision_ref':'r'})

    def test_research_phi_word_never_becomes_registered_label_value(self):
        row=dict(split='test',rights_decision_ref='fixture',chunk_id='c',source_family='f',text='A pesticide research report mentions PHI and 7 days.')
        item=build_r4_evalset.pesticide_item(row,row['text'],'fixture product','rice','2 kg/ha')
        self.assertFalse(item['answerable']);self.assertEqual(item['gold_evidence'],[])
        self.assertEqual(item['pesticide_case']['code'],'evidence_missing_phi_days')

    def test_function_words_never_become_entity_or_citation_cues(self):
        row=dict(split='test',rights_decision_ref='fixture',chunk_id='c',source_family='f',text='This study found wheat yield increased by 10 kg under irrigation.')
        self.assertIsNone(stricter.make_span(row,row['text'],'fact_entity',0,10,1))
        item=stricter.make_span(row,row['text'],'evidence_citation',0,10,1)
        self.assertIn('10 kg',item['question']);self.assertNotIn('This study',item['question'])

    def test_pesticide_word_and_quantity_must_be_in_same_sentence(self):
        row=dict(split='test',rights_decision_ref='fixture',chunk_id='c',source_family='f',text='A pesticide was discussed. Silos were stored for 90 days. Insecticide was applied at 2 kg/ha.')
        for sentence in ('Silos were stored for 90 days.','The insecticide effect lasted 7 days.','A spray was applied at 2 kg/ha.'):
            self.assertIsNone(stricter.pesticide(row,sentence))
        item=stricter.pesticide(row,'Insecticide was applied at 2 kg/ha.')
        self.assertIsNotNone(item);self.assertFalse(item['answerable']);self.assertNotIn('所用农药',item['question'])

    def test_normalized_sentence_cannot_become_original_source_citation(self):
        sentence='Rice yield increased by 10 kg under irrigation.'
        row=dict(split='test',rights_decision_ref='fixture',chunk_id='c',source_family='f',text=sentence.replace('yield increased','yield\nincreased'))
        self.assertIsNone(stricter.make_span(row,sentence,'evidence_citation',0,4,1))
        self.assertIsNotNone(stricter.make_span(row,row['text'],'evidence_citation',0,4,1))


class AnnotationViewTests(unittest.TestCase):
    def fixture(self,forge=False):
        f=fixtures.SelectionViewTests();f.setUp();self.addCleanup(f.doCleanups)
        f.add_leaf('heldout',[('test','wheat test rainfall condition.','test-family','test',{}),('dev','wheat dev drainage condition.','dev-family','dev',{})])
        f.cfg['index_source_runs'].append('heldout');f.config.write_text(json.dumps(f.cfg));m,v=f.view();v.close()
        base=f.root/'data/processed/acquisition-release/view-fixture';dest=f.root/'data/processed/annotation';dest.mkdir(parents=True)
        with closing(sqlite3.connect(base/'selection.sqlite'))as db:rows=db.execute('SELECT cid,pkey,row_sha,length FROM selected ORDER BY ordinal').fetchall()
        for file,sql,values in [('roles','CREATE TABLE roles(pkey TEXT PRIMARY KEY,role TEXT,r1_candidate INTEGER)',[(r[1],'original_evidence',1)for r in rows]),('topics','CREATE TABLE topics(pkey TEXT PRIMARY KEY,blocked INTEGER)',[(r[1],0)for r in rows]),('flags','CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey TEXT,row_sha TEXT,decision_sha TEXT)',[])]:
            with closing(sqlite3.connect(dest/(file+'.sqlite')))as db:
                db.execute(sql)
                if values:db.executemany('INSERT INTO '+file+' VALUES('+','.join('?'for _ in values[0])+')',values)
                db.commit()
        common=dict(corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'])
        dump(dest/'roles.json',dict(common,schema_version=evidence_roles.VERSION,source_snapshot=m['output_id'],outputs=[binding(f.root,dest/'roles.sqlite')]))
        rr=binding(f.root,dest/'roles.json')
        dump(dest/'topics.json',dict(common,schema_version=title_scope.VERSION,active_snapshot=m['output_id'],role_manifest=rr,outputs=[binding(f.root,dest/'topics.sqlite')]))
        tr=binding(f.root,dest/'topics.json')
        dump(dest/'flags.json',dict(common,schema_version=source_integrity.VERSION,active_snapshot=m['output_id'],role_manifest=rr,topic_manifest=tr,outputs=[binding(f.root,dest/'flags.sqlite')]))
        ir=binding(f.root,dest/'flags.json')
        selected={r[0]:r for r in rows}
        with closing(sqlite3.connect(dest/'members.sqlite'))as db:
            db.execute('CREATE TABLE members(cid TEXT PRIMARY KEY,pkey TEXT,row_sha TEXT,doc_id TEXT,family TEXT,split TEXT,doc_version TEXT,text_sha TEXT,index_rights_ref TEXT,quality_evidence_ref TEXT,length INTEGER)')
            for row in f.rows:
                if row['split']=='train'and not(forge and row['source_family']=='safe-family'):continue
                if row['chunk_id']not in selected:continue
                cid,pkey,sha,length=selected[row['chunk_id']]
                db.execute('INSERT INTO members VALUES(?,?,?,?,?,?,?,?,?,?,?)',(cid,pkey,sha,row['doc_id'],row['source_family'],'test'if forge else row['split'],row['doc_version'],row['text_sha256'],row['rights_decision_ref'],None,length))
            db.commit()
        dump(dest/'manifest.json',dict(common,schema_version=VERSION,active_snapshot=m['output_id'],role_manifest=rr,topic_manifest=tr,integrity_manifest=ir,outputs=[binding(f.root,dest/'members.sqlite')]))
        return f,m,base,rr,tr,ir,binding(f.root,dest/'manifest.json')

    def test_actual_test_and_dev_scope_filter_before_search_context_and_df(self):
        args=self.fixture();f=args[0]
        for split,label in [('test','rainfall'),('dev','drainage')]:
            v=AnnotationView(f.root,*args[1:],source_split=split);self.addCleanup(v.close)
            self.assertEqual(v.n,1);hits=v.search('wheat');self.assertEqual(len(hits),1)
            cid=hits[0]['chunk_id'];self.assertEqual(v.get(cid)['split'],split);self.assertIn(label,v.context(cid)['segments'][0]['text'])
            for row in f.rows:
                if row['split']!=split:
                    with self.assertRaises(ValueError):v.get(row['chunk_id'])

    def test_forged_membership_cannot_turn_train_or_dev_source_into_test(self):
        args=self.fixture(forge=True)
        with self.assertRaisesRegex(ValueError,'source identity/split'):AnnotationView(args[0].root,*args[1:])

    def test_stale_scope_and_train_destination_fail(self):
        args=list(self.fixture());bad=dict(args[1],selection_sha256='0'*64)
        with self.assertRaises(ValueError):AnnotationView(args[0].root,bad,*args[2:])
        with self.assertRaises(ValueError):AnnotationView(args[0].root,*args[1:],source_split='train')


class ControlledReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve();self.counter=0
        self.q=dict(query_id='q',query_sha256='qs',split='test',pesticide_safety=False)
        self.e=[dict(annotation_id='e'+str(i),query=self.q,query_id='q',query_sha256='qs',source_split='test',record=dict(chunk_id='c'+str(i),split='test',text='Rice soil moisture evidence.'))for i in range(2)]
        self.qrow=dict(query=self.q,query_sha256='qs',pooled_annotation_ids=['e0','e1'])
        self.roster=dict(synthetic=True,people={})
        self.proof=self.root/'controlled-fixture.json';dump(self.proof,dict(synthetic=True,scope='Synthetic test identity/authorization/search record, never a real expert'))
        for person in ('a','b'):self.roster['people'][person]=dict(role='domain_expert',authorization_evidence=binding(self.root,self.proof),independent_identity_ref=binding(self.root,self.proof))

    def run_import(self,reviews):
        self.counter+=1
        for row in [self.qrow]+self.e:row['item_sha256']=item_signature(row)
        packet=self.root/'packet';packet.mkdir(exist_ok=True)
        for file,rows in [('query-review.jsonl',[self.qrow]),('evidence-review.jsonl',self.e)]:
            (packet/file).write_text(''.join(json.dumps(r)+'\n'for r in rows))
        for file in ('queries-manifest.json','scope-manifest.json'):dump(self.root/file,dict(inputs=[],outputs=[]))
        pm=self.root/'pool.json';dump(pm,dict(inputs=[],outputs=[binding(self.root,packet/f)for f in ('query-review.jsonl','evidence-review.jsonl')],query_manifest=binding(self.root,self.root/'queries-manifest.json'),source_manifest=binding(self.root,self.root/'scope-manifest.json')))
        dump(self.root/'roster.json',self.roster);(self.root/'reviews.jsonl').write_text(''.join(json.dumps(r)+'\n'for r in reviews))
        # Mirror the implementation inside the controlled synthetic fixture.
        code=self.root/'review-implementation.py';code.write_bytes(Path(review_module.__file__).read_bytes())
        with patch.object(review_module,'__file__',str(code)):
            return import_reviews(self.root,pm,self.root/'reviews.jsonl',self.root/'roster.json','review-fixture-'+str(self.counter))

    def review(self,kind,key,reviewer='a',**kwargs):
        target=self.qrow if kind=='query'else self.e[int(key[-1])]
        return dict(target_type=kind,target_id=key,item_sha256=item_signature(target),reviewer=reviewer,reviewed_at='2026-01-01T00:00:00+00:00',basis='Synthetic controlled test only',decision='accept',**kwargs)

    def complete(self):
        return [self.review('query','q',answerable=True,independence_approved=True,outside_pool_search_record=binding(self.root,self.proof)),self.review('evidence','e0',relevance=2,evidence_span=[0,4],evidence_quote='Rice'),self.review('evidence','e1',relevance=0)]

    def test_empty_reviews_never_produce_gold_or_rates(self):
        r=self.run_import([]);self.assertEqual(r['reviewed_queries'],0);self.assertEqual(r['reviewed_qrel_rows'],0);self.assertIsNone(r['hit_at_5']);self.assertFalse(r['formal_R2_eligible'])

    def test_complete_synthetic_reviews_still_not_formal_and_keep_grade_zero(self):
        r=self.run_import(self.complete());self.assertEqual(r['reviewed_queries'],1);self.assertEqual(r['reviewed_qrel_rows'],2);self.assertFalse(r['formal_R2_eligible']);self.assertTrue(r['synthetic_review_inputs'])

    def test_invalid_labels_versions_identity_timestamp_and_span_fail(self):
        for key,value,index in [('answerable',None,0),('independence_approved','yes',0),('outside_pool_search_record',None,0),('relevance',True,1),('relevance',None,1),('relevance','2',1),('relevance',2.0,1),('evidence_quote','Wheat',1),('item_sha256','changed',1),('reviewer','unknown',1),('reviewed_at','2026-01-01',1)]:
            rows=self.complete();rows[index][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):self.run_import(rows)

    def test_duplicate_reviewers_and_disagreement_are_not_votes(self):
        rows=self.complete()
        with self.assertRaisesRegex(ValueError,'duplicate'):self.run_import(rows+[deepcopy(rows[1])])
        other=self.review('evidence','e0',reviewer='b',relevance=0)
        self.assertEqual(self.run_import(rows+[other])['reviewed_queries'],0)

    def test_pesticide_two_people_all_pool_and_positive_evidence_required(self):
        self.q['pesticide_safety']=True;rows=self.complete();self.assertEqual(self.run_import(rows)['reviewed_queries'],0)
        rows+= [dict(r,reviewer='b')for r in rows];self.assertEqual(self.run_import(rows)['reviewed_queries'],1)
        rows=self.complete();rows[1]=self.review('evidence','e0',relevance=0);rows+=[dict(r,reviewer='b')for r in rows]
        self.assertEqual(self.run_import(rows)['reviewed_queries'],0)
        self.q['pesticide_safety']=False;rows=self.complete()[:2];self.assertEqual(self.run_import(rows)['reviewed_queries'],0)

    def test_cross_query_evidence_cannot_be_substituted(self):
        self.e[0]['query_id']='another'
        with self.assertRaisesRegex(ValueError,'another query'):self.run_import(self.complete())
