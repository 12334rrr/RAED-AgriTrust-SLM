from pathlib import Path
from contextlib import closing
import json, math, sqlite3, tempfile, unittest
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
                p=dict(record_id=rid,doc_id=doc,source_hash=source,metadata=metadata,content=dict(text=text,title=label))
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

if __name__=='__main__':unittest.main()
