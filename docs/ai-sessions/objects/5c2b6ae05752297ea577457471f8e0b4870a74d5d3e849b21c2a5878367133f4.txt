from pathlib import Path
from contextlib import closing
import json, math, sqlite3, tempfile, unittest
import importlib.util
from unittest.mock import patch
from raed_agritrust.selection_view import build,View,VERSION,activate
from raed_agritrust.auto_release.index_v2 import build_sharded_index
from raed_agritrust.data_pipeline.contract import text_hash,digest,file_hash
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.text import CjkBigramTokenizer


class SelectionViewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
        self.inputs=[];self.rows=[]
        self.add_leaf('left',[
            ('a','shared risk claim.','risk-family','train',{}),
            ('b','shared risk claim changed.','other-family','test',{}),
            ('e','Another sibling condition.','risk-family','train',{}),
            ('c','wheat irrigation soil soil.','safe-family','train',{'language':'en','crop':['wheat']})])
        self.add_leaf('right',[('d','wheat irrigation yield.','new-family','train',{'language':'en'})])
        self.cfg={'schema_version':VERSION,'inputs':self.inputs,'lexical_audits':[],'index_source_runs':['left','right'],'reserve_bytes':0}
        a,b=self.rows[0]['chunk_id'],self.rows[1]['chunk_id']
        rel=self.root/'data/quarantine/relations.jsonl';rel.parent.mkdir(parents=True,exist_ok=True);rel.write_text(json.dumps({'left_chunk_id':a,'right_chunk_id':b})+'\n')
        audit=self.root/'data/manifests/near/consumption.json';audit.parent.mkdir(parents=True)
        audit.write_text(json.dumps(dict(schema_version='global-lexical-near-audit-v1',status='lexical_audit_complete',corpus_path=self.inputs[0]['path'],corpus_sha256=self.inputs[0]['sha256'],artifacts=[dict(path=str(rel.relative_to(self.root)),sha256=file_hash(rel))])))
        # The canonical relations artifact keeps its protocol filename.
        canonical=rel.with_name('relations.jsonl');self.assertEqual(canonical,rel)
        self.cfg['lexical_audits']=[dict(path=str(audit.relative_to(self.root)),sha256=file_hash(audit))]
        self.config=self.root/'configs/view.json';self.config.parent.mkdir(parents=True);self.config.write_text(json.dumps(self.cfg))

    def add_leaf(self,name,rows):
        base=self.root/'data/processed/acquisition-release'/name;base.mkdir(parents=True)
        parent=self.root/'data/quarantine/full-unification'/name/'state.sqlite';parent.parent.mkdir(parents=True)
        originals=[]
        with closing(sqlite3.connect(parent))as db:
            db.execute('CREATE TABLE records(rid TEXT PRIMARY KEY,payload BLOB)')
            for label,text,family,split,metadata in rows:
                rid=digest(label);sha=text_hash(text);doc=digest(['doc',label]);source=digest(['source',label])
                p=dict(record_id=rid,doc_id=doc,source_hash=source,metadata=metadata,content=dict(text=text,title=label),upstream_locator={'type':'fixture'})
                db.execute('INSERT INTO records VALUES(?,?)',(rid,Store.pack(p)))
                row=dict(chunk_id=digest(['chunk',label]),record_id=rid,doc_id=doc,source_id=name,source_hash=source,doc_version=sha,
                    source_family=family,split_group_id=family,split=split,text=text,text_sha256=sha,char_start=0,char_end=len(text),
                    rights_decision_ref='rights',quality_decision_ref='quality',upstream_locator=dict(path='data/raw/fixture'),source_attribution={},license='fixture',license_scope='fixture')
                originals.append(row);self.rows.append(row)
            db.commit()
        cp=base/'knowledge_corpus.jsonl';cp.write_text(''.join(json.dumps(r)+'\n'for r in originals))
        with closing(sqlite3.connect(base/'lookup.sqlite'))as db:
            db.execute('CREATE TABLE chunks(id TEXT PRIMARY KEY,payload BLOB)');db.executemany('INSERT INTO chunks VALUES(?,?)',[(r['chunk_id'],Store.pack(r))for r in originals])
            db.commit()
        if name=='right':(base/'lookup.sqlite').unlink()  # Actual article leaves have no lookup sidecar.
        build_sharded_index(cp,base/'index',corpus_sha256=file_hash(cp),n_shards=2,log=lambda *a:None)
        m=dict(schema_version='acquisition-index-release-v2',output_id=name,corpus_sha256=file_hash(cp),
               indexed_id_coverage=1.0,source_parent_database=dict(path=str(parent.relative_to(self.root)),sha256=file_hash(parent)))
        mp=self.root/'data/manifests'/name/'consumption.json';mp.parent.mkdir(parents=True);mp.write_text(json.dumps(m));(base/'consumption.json').write_bytes(mp.read_bytes())
        self.inputs.append(dict(run_id=name,path=str(cp.relative_to(self.root)),sha256=file_hash(cp),consumption_path=str(mp.relative_to(self.root)),consumption_sha256=file_hash(mp)))

    def view(self):
        m=build(self.root,self.config,'view-fixture');view=View(self.root,m,self.root/'data/processed/acquisition-release/view-fixture');self.addCleanup(view.close);return m,view

    def test_complete_lexical_family_is_removed_before_search_and_context(self):
        m,v=self.view();self.assertEqual(m['index_eligible_chunks'],2);self.assertEqual(m['additional_quarantine_from_lexical_closure'],3)
        for row in self.rows[:3]:
            with self.assertRaises(ValueError):v.get(row['chunk_id'])
            with self.assertRaises(ValueError):v.context(row['chunk_id'])
        self.assertEqual(v.search('shared risk'),[])
        items,cursor=v.page(0,1);self.assertIsNotNone(cursor);self.assertEqual(len(v.page(cursor,1)[0]),1)

    def test_global_bm25_statistics_only_include_selected_documents(self):
        m,v=self.view();results=v.search('wheat soil',5);rows=self.rows[3:]
        tok=CjkBigramTokenizer();values={r['chunk_id']:tok.tokenize(r['text'])for r in rows};avg=sum(map(len,values.values()))/len(values)
        expected={}
        for cid,tokens in values.items():
            score=0
            for term in set(tok.tokenize('wheat soil')):
                df=sum(term in t for t in values.values());tf=tokens.count(term)
                if tf:score+=math.log(1+(len(values)-df+.5)/(df+.5))*tf*2.2/(tf+1.2*(.25+.75*len(tokens)/avg))
            expected[cid]=score
        self.assertEqual([r['chunk_id']for r in results],[cid for cid,_ in sorted(expected.items(),key=lambda x:(-x[1],x[0]))])
        for result in results:self.assertAlmostEqual(result['score'],expected[result['chunk_id']],places=12)

    def test_metadata_inheritance_keeps_explicit_missing_reasons_and_original_text(self):
        _,v=self.view();row=v.get(self.rows[3]['chunk_id'])
        self.assertEqual(row['crop'],['wheat']);self.assertEqual(row['language'],'en');self.assertIsNone(row['region'])
        self.assertEqual(row['text'],self.rows[3]['text']);self.assertEqual(row['rights_decision_ref'],'rights')
        self.assertEqual(row['context_metadata_provenance']['field_states']['region'],'not_recorded_in_frozen_parent_metadata')
        context=v.context(row['chunk_id']);self.assertTrue(context['source_complete']);self.assertEqual(context['segments'][0]['text'],row['text'])

    def test_tampered_dependency_or_selection_fails_closed(self):
        m,v=self.view();path=self.root/m['index_sources'][0]['dependencies'][-1]['path']
        with path.open('ab')as f:f.write(b'tamper')
        with self.assertRaises(ValueError):View(self.root,m,self.root/'data/processed/acquisition-release/view-fixture')

    def structural_fixture(self,cid=None):
        m,v=self.view();v.close();work=self.root/'data/interim/scope';work.mkdir(parents=True)
        exclusions=work/'_excluded.jsonl';exclusions.write_text(json.dumps(dict(chunk_id=cid or self.rows[-1]['chunk_id'],reason='flattened_block_contains_excluded_media'))+'\n')
        raw=work/'_raw.json';raw.write_text('[]')
        def ref(p):return dict(path=str(p.relative_to(self.root)),sha256=file_hash(p))
        report=work/'_report.json';report.write_text(json.dumps(dict(schema_version='jats-nested-media-scope-v1',status='complete',
            all_selected_parents_evaluated=True,all_jats_position_nodes_and_original_hashes_verified=True,
            source_view=ref(self.root/'data/manifests/view-fixture/consumption.json'),source_selection_sha256=m['selection_sha256'],
            source_corpus_sha256=m['corpus_sha256'],exclusions=ref(exclusions),raw_bindings=ref(raw),dependencies=[],
            counts=dict(excluded_selected_chunks=1),scope='Synthetic gate fixture; not a real source audit.')))
        cfg=dict(self.cfg,structural_audit=ref(report));path=self.config.with_name('scope-view.json');path.write_text(json.dumps(cfg))
        return path,cfg,report,ref

    def test_structural_exclusions_subtract_actual_search_and_context_members(self):
        path,_,report,ref=self.structural_fixture()
        m=build(self.root,path,'scope-view-fixture');v=View(self.root,m,self.root/'data/processed/acquisition-release/scope-view-fixture');self.addCleanup(v.close)
        self.assertEqual(m['index_eligible_chunks'],1);self.assertEqual(m['additional_quarantine_from_structural_scope'],1)
        self.assertEqual(v.search('yield'),[])
        with self.assertRaises(ValueError):v.context(self.rows[-1]['chunk_id'])
        # A fabricated fixture report may only subtract candidates; actual
        # activation requires independent raw-source replay, which rejects it.
        from raed_agritrust.auto_release.jats_scope_reference import verify_scope
        with self.assertRaises(ValueError):verify_scope(self.root,ref(report))

    def wiki_fixture(self):
        m,v=self.view();v.close();work=self.root/'data/interim/wiki-scope';work.mkdir(parents=True)
        def ref(p):return dict(path=str(p.relative_to(self.root)),sha256=file_hash(p))
        exclusions=work/'_excluded.jsonl';exclusions.write_text(json.dumps(dict(chunk_id=self.rows[-1]['chunk_id'],reason='non_prose_section',non_prose_overlaps=[{'fixture':True}]))+'\n')
        checked=work/'_checked.jsonl';checked.write_text('')
        report=work/'_report.json';report.write_text(json.dumps(dict(schema_version='selected-wiki-nonprose-audit-v1',status='complete',
            all_selected_wiki_cohorts_evaluated=True,all_archived_heading_node_chains_verified=True,
            source_view=ref(self.root/'data/manifests/view-fixture/consumption.json'),source_selection_sha256=m['selection_sha256'],source_corpus_sha256=m['corpus_sha256'],
            exclusions=ref(exclusions),checked=ref(checked),dependencies=[],counts={'excluded_selected_chunks':1})))
        cfg=dict(self.cfg,wiki_section_audit=ref(report));path=self.config.with_name('wiki-view.json');path.write_text(json.dumps(cfg))
        return path,cfg,report,ref

    def test_wiki_exclusion_removes_postings_pagination_and_context(self):
        path,cfg,_,_=self.wiki_fixture();m=build(self.root,path,'wiki-view-fixture')
        v=View(self.root,m,self.root/'data/processed/acquisition-release/wiki-view-fixture');self.addCleanup(v.close)
        self.assertEqual(m['index_eligible_chunks'],1);self.assertEqual(m['additional_quarantine_from_wiki_sections'],1)
        self.assertEqual(v.search('yield'),[]);self.assertEqual(len(v.page(0,20)[0]),1)
        for method in (v.get,v.context):
            with self.assertRaises(ValueError):method(self.rows[-1]['chunk_id'])
        # Synthetic subtraction fixture cannot serve as raw-source evidence.
        from raed_agritrust.wiki_section_reference import verify_scope
        with self.assertRaises(AssertionError):verify_scope(self.root,cfg['wiki_section_audit'])

    def test_wiki_report_must_match_complete_prior_union_and_dependency_hashes(self):
        path,cfg,report,ref=self.wiki_fixture();data=json.loads(report.read_text());data['source_corpus_sha256']='0'*64
        report.write_text(json.dumps(data));cfg['wiki_section_audit']=ref(report);path.write_text(json.dumps(cfg))
        with self.assertRaisesRegex(ValueError,'exact prior selection'):build(self.root,path,'wiki-mismatched-fixture')

    def test_incomplete_wiki_audit_does_not_subtract_anything(self):
        path,cfg,report,ref=self.wiki_fixture();data=json.loads(report.read_text());data['all_selected_wiki_cohorts_evaluated']=False
        report.write_text(json.dumps(data));cfg['wiki_section_audit']=ref(report);path.write_text(json.dumps(cfg))
        with self.assertRaisesRegex(ValueError,'complete Wiki section audit'):build(self.root,path,'wiki-incomplete-fixture')

    def test_unknown_structural_exclusion_is_rejected(self):
        path,_,_,_=self.structural_fixture('f'*64)
        with self.assertRaises(ValueError):build(self.root,path,'scope-unknown-fixture')

    def test_structural_report_cannot_be_reused_for_an_expanded_union(self):
        path,cfg,_,_=self.structural_fixture()
        self.add_leaf('extra',[('x','Another wheat source.','extra-family','train',{})])
        cfg['inputs']=self.inputs;cfg['index_source_runs']=['left','right','extra'];path.write_text(json.dumps(cfg))
        with self.assertRaisesRegex(ValueError,'identical frozen union'):build(self.root,path,'scope-expanded-fixture')

    def test_activation_requires_independent_nested_scope_replay(self):
        m,_=self.view();p=self.root/'docs/research/old-audit.json';p.parent.mkdir(parents=True)
        flags=('complete_selection_independently_reconstructed','all_original_fields_preserved','all_actual_index_members_verified',
               'all_parent_metadata_and_child_spans_verified','logical_corpus_hash_verified','selected_context_membership_verified')
        p.write_text(json.dumps(dict(schema_version='frozen-selection-index-independent-audit-v1',status='passed',run_id='view-fixture',
            consumption_sha256=file_hash(self.root/'data/manifests/view-fixture/consumption.json'),index_eligible_chunks=m['index_eligible_chunks'],
            corpus_sha256=m['corpus_sha256'],**{key:True for key in flags})))
        with self.assertRaisesRegex(ValueError,'nested JATS scope verification'):activate(self.root,'view-fixture',p,'previous')

    def test_structural_scope_report_requires_full_evaluation(self):
        path,cfg,report,ref=self.structural_fixture();data=json.loads(report.read_text());data['all_selected_parents_evaluated']=False
        report.write_text(json.dumps(data));cfg['structural_audit']=ref(report);path.write_text(json.dumps(cfg))
        with self.assertRaises(ValueError):build(self.root,path,'scope-incomplete-fixture')

    def test_immutable_output_and_activation_require_full_audit(self):
        m,_=self.view()
        with self.assertRaises(FileExistsError):build(self.root,self.config,'view-fixture')
        p=self.root/'docs/research/audit.json';p.parent.mkdir(parents=True);p.write_text(json.dumps(dict(status='passed')))
        with self.assertRaises(ValueError):activate(self.root,'view-fixture',p,'previous')

    def test_missing_physical_index_or_changed_parent_prevents_publication(self):
        # A metadata parent with a different frozen text cannot support a child.
        from raed_agritrust.selection_view import parent_fields
        row=self.rows[3];parent=dict(record_id=row['record_id'],doc_id=row['doc_id'],source_hash=row['source_hash'],metadata={},content={'text':'Different source'})
        with self.assertRaises(ValueError):parent_fields(parent,row,{'path':'fixture','sha256':'x'})
        self.cfg['index_source_runs']=['left'];self.config.write_text(json.dumps(self.cfg))
        with self.assertRaises(ValueError):build(self.root,self.config,'missing-index-fixture')

    def test_selected_near_stream_matches_materialized_oracle_and_closes_full_leaf_union(self):
        from raed_agritrust.near_duplicate_audit import run,VERSION as NEAR_VERSION,MASK
        from raed_agritrust.selection_view import lexical_source_bindings
        body=' '.join('word'+chr(97+i//26)+chr(97+i%26)for i in range(180))
        self.add_leaf('longs', [('long-a',body+' dose 40 mg','long-a','train',{}),('long-b',body+' dose 4 mg','long-b','test',{})])
        self.cfg['index_source_runs'].append('longs');self.config.write_text(json.dumps(self.cfg))
        m,v=self.view();base=self.root/'data/processed/acquisition-release/view-fixture'
        mp=self.root/'data/manifests/view-fixture/consumption.json'
        cfg=dict(schema_version=NEAR_VERSION,hamming_radius=3,shingle_width=3,min_features=5,jaccard_min_percent=90,
            source_kind='selected_view',corpus_sha256=m['corpus_sha256'],consumption_path=str(mp.relative_to(self.root)),consumption_sha256=file_hash(mp),reserve_bytes=0)
        near=self.root/'configs/near.json';near.write_text(json.dumps(cfg))
        with patch('raed_agritrust.near_duplicate_audit.signature',return_value=MASK):a=run(self.root,near,'selected-near')
        materialized=self.root/'materialized.jsonl'
        materialized.write_bytes(''.join(json.dumps(item['record'],ensure_ascii=False,sort_keys=True)+'\n'for item in v.page(0,20)[0]).encode('utf-8'))
        self.assertEqual(file_hash(materialized),m['corpus_sha256'])
        cfg.pop('source_kind');cfg['corpus_path']='materialized.jsonl'
        physical_config=self.root/'configs/materialized-near.json';physical_config.write_text(json.dumps(cfg))
        with patch('raed_agritrust.near_duplicate_audit.signature',return_value=MASK):b=run(self.root,physical_config,'materialized-near')
        self.assertEqual(a['metrics'],b['metrics']);self.assertEqual(a['metrics']['lexical_near_relations'],1)
        self.assertEqual((self.root/a['artifacts'][0]['path']).read_bytes(),(self.root/b['artifacts'][0]['path']).read_bytes())
        self.assertNotIn('corpus_path',a);self.assertEqual(a['source_kind'],'selected_view')
        self.assertEqual(a['formal_R1'],0)
        changed=[dict(i)for i in self.inputs];changed[0]['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'identical frozen subset'):lexical_source_bindings(self.root,a,changed,self.cfg['index_source_runs'])
        ap=self.root/'data/manifests/selected-near/consumption.json'
        self.cfg['lexical_audits'].append(dict(path=str(ap.relative_to(self.root)),sha256=file_hash(ap)))
        closed_config=self.root/'configs/closed-view.json';closed_config.write_text(json.dumps(self.cfg))
        closed=build(self.root,closed_config,'closed-view-fixture')
        self.assertEqual(closed['index_eligible_chunks'],2)
        script=Path(__file__).resolve().parents[1]/'scripts/audit_selected_index.py'
        spec=importlib.util.spec_from_file_location('independent_selected_audit',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        output=self.root/'docs/research/selected-audit.json'
        report=module.audit(self.root,closed_config,'closed-view-fixture',output)
        self.assertTrue(report['lexical_source_bindings_independently_verified'])
        self.assertEqual(report['index_eligible_chunks'],2)
        with self.assertRaises(FileExistsError):module.audit(self.root,closed_config,'closed-view-fixture',output)
        # Verify a real, unpatched signature audit with the separate scalar algorithm.
        real_config=self.root/'configs/real-near.json';real_cfg=json.loads(near.read_text());real_config.write_text(json.dumps(real_cfg))
        real=run(self.root,real_config,'real-selected-near')
        self.assertGreater(real['metrics']['lexical_near_relations'],0)
        script=script.with_name('verify_lexical_relations.py');spec=importlib.util.spec_from_file_location('independent_lexical_relations',script)
        verifier=importlib.util.module_from_spec(spec);spec.loader.exec_module(verifier)
        report=verifier.audit(self.root,'real-selected-near',self.root/'docs/research/real-near-verified.json')
        self.assertTrue(report['full_family_group_edge_closure_reconstructed'])
        self.assertEqual(report['all_actual_member_fields_checked'],m['index_eligible_chunks'])

    def test_selected_near_rejects_false_logical_hash_without_a_completed_report(self):
        from raed_agritrust.near_duplicate_audit import run,VERSION as NEAR_VERSION
        m,v=self.view();v.close();base=self.root/'data/processed/acquisition-release/view-fixture'
        mp=self.root/'data/manifests/view-fixture/consumption.json';m['corpus_sha256']='0'*64
        mp.write_text(json.dumps(m));(base/'consumption.json').write_bytes(mp.read_bytes())
        cfg=dict(schema_version=NEAR_VERSION,hamming_radius=3,shingle_width=3,min_features=5,jaccard_min_percent=90,
            source_kind='selected_view',corpus_sha256=m['corpus_sha256'],consumption_path=str(mp.relative_to(self.root)),consumption_sha256=file_hash(mp),reserve_bytes=0)
        near=self.root/'configs/near.json';near.write_text(json.dumps(cfg))
        with self.assertRaisesRegex(ValueError,'logical corpus hash mismatch'):run(self.root,near,'false-logical-near')
        self.assertFalse((self.root/'data/manifests/false-logical-near/consumption.json').exists())

if __name__=='__main__':unittest.main()
