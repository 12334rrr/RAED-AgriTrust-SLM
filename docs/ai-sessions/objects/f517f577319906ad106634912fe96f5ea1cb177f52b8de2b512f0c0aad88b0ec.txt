"""Independent exact-key graph, full byte pointers/parents and BM25 oracle."""
from pathlib import Path
from collections import Counter
from functools import lru_cache
import argparse,hashlib,json,math,re,sqlite3,unicodedata,zlib
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.text import CjkBigramTokenizer
from raed_agritrust.selection_view import View


def audit(root,config,run,out):
    root=Path(root).resolve();config=Path(config).resolve();out=Path(out).resolve()
    if not __debug__:raise RuntimeError('independent assertions require normal Python mode')
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run)or not config.is_relative_to(root)or not out.is_relative_to(root/'docs/research'):raise ValueError('private local config/output and safe run ID required')
    if out.exists():raise FileExistsError('immutable independent audit exists')
    script_sha=file_hash(Path(__file__))
    mp=root/'data/manifests'/run/'consumption.json';msha=file_hash(mp);m=json.loads(mp.read_text())
    assert m.get('schema_version')=='frozen-selection-index-view-v1'and m.get('status')=='ready'and m.get('output_id')==run
    assert file_hash(config)==m['config_sha256'];cfg=json.loads(config.read_text());base=root/'data/processed/acquisition-release'/run
    assert file_hash(base/'consumption.json')==msha and file_hash(base/'selection.sqlite')==m['selection_sha256']

    def sha(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    def key(text):return hashlib.sha256(' '.join(unicodedata.normalize('NFC',text).split()).encode()).hexdigest()
    def original(row):return sha({k:v for k,v in row.items()if k not in ('consolidation_source_run','consolidation_provenance_restored')})
    def rows(path):
        with path.open()as reader:
            for line in reader:yield json.loads(line)
    checked_paths={}
    def check(ref):
        p=(root/ref['path']).resolve();assert p.is_relative_to(root)
        if str(p)not in checked_paths:assert file_hash(p)==ref['sha256'];checked_paths[str(p)]=ref['sha256']
        else:assert checked_paths[str(p)]==ref['sha256']
        return p

    legacy_connections={}
    def repaired(ref,row):
        if row.get('source_hash')and row.get('upstream_locator'):return row
        pref=ref['normalized_database'];path=check(pref)
        if str(path)not in legacy_connections:legacy_connections[str(path)]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        d=legacy_connections[str(path)];parent=json.loads(zlib.decompress(d.execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()[0]))
        assert parent['doc_id']==row['doc_id'] and parent['source_family']==row['source_family'] and parent['source_id']==row['source_id']
        assert parent['content']['text'][row['char_start']:row['char_end']]==row['text']
        assert d.execute('SELECT group_id,split FROM split_groups WHERE family=?',(parent['source_family'],)).fetchone()==(row['split_group_id'],row['split'])
        assert file_hash(root/parent['upstream_locator']['path'])==parent['source_hash']
        return dict(row,source_hash=parent['source_hash'],upstream_locator=parent['upstream_locator'],consolidation_provenance_restored=True)

    # Unlike the publisher's per-input-row array, vertices here are unique text keys.
    parents={};weights={};bits={};owners={};canonical={};cid_keys={};input_count=0
    def find(k):
        while parents[k]!=k:parents[k]=parents[parents[k]];k=parents[k]
        return k
    def join(a,b):
        a,b=find(a),find(b)
        if a==b:return
        if weights[a]<weights[b]:a,b=b,a
        parents[b]=a;weights[a]+=weights[b];bits[a]|=bits[b]

    for ref in cfg['inputs']:
        cp=check({'path':ref['path'],'sha256':ref['sha256']});check({'path':ref['consumption_path'],'sha256':ref['consumption_sha256']})
        for row in rows(cp):
            row=repaired(ref,row)
            k=key(row['text']);bit={'train':1,'dev':2,'test':4}[row['split']];input_count+=1
            assert hashlib.sha256(row['text'].encode()).hexdigest()==row['text_sha256'] and len(row['text'])==row['char_end']-row['char_start']
            if k not in parents:
                parents[k]=k;weights[k]=1;bits[k]=bit;canonical[k]=(row['chunk_id'],ref['run_id'],original(row))
            else:bits[find(k)]|=bit
            assert cid_keys.setdefault(row['chunk_id'],k)==k
            for kind,value in (('family',row['source_family']),('group',row['split_group_id'])):
                label=(kind,value)
                if label in owners:join(k,owners[label])
                else:owners[label]=k
        print('independent text-key graph',ref['run_id'],input_count,flush=True)
    before={k for k in canonical if bits[find(k)].bit_count()==1}
    edge_count=0
    for reference in cfg['lexical_audits']:
        ap=check(reference);a=json.loads(ap.read_text());assert a['status']=='lexical_audit_complete'and a['schema_version']=='global-lexical-near-audit-v1'
        if a.get('source_kind','jsonl')=='selected_view':
            vr=a['source_view'];vm=json.loads(check(vr).read_text());name=vm['output_id']
            assert re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',name)
            assert vm['schema_version']=='frozen-selection-index-view-v1'and vm['status']=='ready'and vm['indexed_id_coverage']==1.0
            assert vm['corpus_sha256']==a['corpus_sha256']and vr['sha256']==a['consumption_sha256']and a['metrics']['observed_records']==vm['index_eligible_chunks']
            current={i['run_id']:i for i in cfg['inputs']}
            assert vm['inputs']and all(current.get(i['run_id'])==i for i in vm['inputs'])
            sr={'path':f'data/processed/acquisition-release/{name}/selection.sqlite','sha256':vm['selection_sha256']}
            assert sr in a['dependencies'];check(sr)
            check({'path':f'data/processed/acquisition-release/{name}/consumption.json','sha256':vr['sha256']})
            for dependency in a['dependencies']:check(dependency)
        else:
            assert a.get('source_kind','jsonl')=='jsonl'
            check({'path':a['corpus_path'],'sha256':a['corpus_sha256']})
            assert any(s['index_manifest']['corpus_sha256']==a['corpus_sha256']for s in m['index_sources'])
        for artifact in a['artifacts']:
            p=check(artifact)
            if p.name=='relations.jsonl':
                for edge in rows(p):join(cid_keys[edge['left_chunk_id']],cid_keys[edge['right_chunk_id']]);edge_count+=1
    expected={k:v for k,v in canonical.items()if bits[find(k)].bit_count()==1}
    assert input_count==m['input_rows'] and len(canonical)==m['exact_unique_before_closure']
    assert len(before)==m['exact_only_selected']
    assert len(before)-len(expected)==m['additional_quarantine_from_lexical_closure'] and edge_count==m['lexical_relation_edges_consumed']
    structural_proof=None;scope_raw_refs=[]
    assert cfg.get('structural_audit')==m.get('structural_audit')
    if cfg.get('structural_audit'):
        scope=json.loads(check(cfg['structural_audit']).read_text());source=json.loads(check(scope['source_view']).read_text())
        assert source['inputs']==cfg['inputs']and source['lexical_audits']==cfg['lexical_audits']
        sp=check({'path':f"data/processed/acquisition-release/{source['output_id']}/selection.sqlite",'sha256':source['selection_sha256']})
        from contextlib import closing
        with closing(sqlite3.connect(sp.as_uri()+'?mode=ro',uri=True))as sdb:
            assert {cid for cid, in sdb.execute('SELECT cid FROM selected')}=={v[0]for v in expected.values()}
        from raed_agritrust.auto_release.jats_scope_reference import verify_scope
        blocked,structural_proof=verify_scope(root,cfg['structural_audit'])
        assert blocked.issubset({v[0]for v in expected.values()})and len(blocked)==m['additional_quarantine_from_structural_scope']
        expected={k:v for k,v in expected.items()if v[0]not in blocked}
        scope_raw_refs=json.loads(check(scope['raw_bindings']).read_text())
    else:assert m.get('additional_quarantine_from_structural_scope',0)==0
    wiki_proof=None
    assert cfg.get('wiki_section_audit')==m.get('wiki_section_audit')
    if cfg.get('wiki_section_audit'):
        wiki_scope=json.loads(check(cfg['wiki_section_audit']).read_text());prior=json.loads(check(wiki_scope['source_view']).read_text())
        assert prior['inputs']==cfg['inputs'] and prior['lexical_audits']==cfg['lexical_audits'] and prior.get('structural_audit')==cfg.get('structural_audit')
        sp=check({'path':f"data/processed/acquisition-release/{prior['output_id']}/selection.sqlite",'sha256':prior['selection_sha256']})
        with sqlite3.connect(sp.as_uri()+'?mode=ro',uri=True)as prior_db:
            assert {cid for cid, in prior_db.execute('SELECT cid FROM selected')}=={v[0] for v in expected.values()}
        from raed_agritrust.wiki_section_reference import verify_scope as verify_wiki_scope
        wiki_blocked,wiki_proof=verify_wiki_scope(root,cfg['wiki_section_audit'])
        assert wiki_blocked.issubset({v[0] for v in expected.values()}) and len(wiki_blocked)==m['additional_quarantine_from_wiki_sections']
        expected={k:v for k,v in expected.items()if v[0]not in wiki_blocked}
    else:assert m.get('additional_quarantine_from_wiki_sections',0)==0
    assert len(expected)==m['index_eligible_chunks']
    del parents,weights,bits,owners,cid_keys,before
    for connection in legacy_connections.values():connection.close()

    db=sqlite3.connect((base/'selection.sqlite').as_uri()+'?mode=ro',uri=True)
    assert db.execute('SELECT count(*)FROM selected').fetchone()[0]==len(expected)
    assert db.execute('SELECT count(*)FROM selected s LEFT JOIN metadata m ON s.pkey=m.pkey WHERE m.pkey IS NULL').fetchone()[0]==0
    assert db.execute('SELECT count(*)FROM metadata m WHERE NOT EXISTS(SELECT 1 FROM selected s WHERE s.pkey=m.pkey)').fetchone()[0]==0

    parent_connections={};references={}
    for cohort in cfg['inputs']:
        current=cohort
        for _ in range(6):
            leafpath=check({'path':current['consumption_path'],'sha256':current['consumption_sha256']});leaf=json.loads(leafpath.read_text())
            if leaf.get('source_parent_database'):ref=leaf['source_parent_database'];break
            if leaf.get('input_database_sha256'):
                ref={'path':f"data/quarantine/full-unification/{leaf['base_run']}/state.sqlite",'sha256':leaf['input_database_sha256']};break
            if current.get('normalized_database'):ref=current['normalized_database'];break
            current=leaf['input']
        else:raise AssertionError('missing independent parent binding')
        assert ref==m['parent_references'][cohort['run_id']]
        path=check(ref);references[cohort['run_id']]=ref
        if ref['path']not in parent_connections:parent_connections[ref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)

    @lru_cache(maxsize=256)
    def parent(path,rid):
        blob=parent_connections[path].execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()[0]
        result=json.loads(zlib.decompress(blob));return result,hashlib.sha256(result['content']['text'].encode()).hexdigest(),sha(result)

    physical={};indices=[];handles={};params=None
    from raed_agritrust.auto_release.index_v2 import ShardedBM25Index
    for n,ref in enumerate(m['index_sources']):
        for dependency in ref['dependencies']:check(dependency)
        index=ShardedBM25Index(root/ref['base']/'index');indices.append(index)
        assert index.manifest==ref['index_manifest']
        if params is None:params=index.manifest
        else:assert all(index.manifest.get(k)==params.get(k)for k in ('tokenizer_id','include_unigrams','k1','b'))
        for connection in index._connections():
            for cid,doc,split,source,length in connection.execute('SELECT chunk_id,doc_id,split,source_id,length FROM docs'):
                physical.setdefault((n,cid),(doc,split,source,length))
        handles[n]=(root/ref['corpus_path']).open('rb')

    queries=('wheat irrigation soil yield','水稻 灌溉 土壤');tokenizer=CjkBigramTokenizer(include_unigrams=params['include_unigrams'])
    terms={q:set(tokenizer.tokenize(q))for q in queries};all_terms=set.union(*terms.values());df=Counter();query_rows={q:[]for q in queries}
    seen=set();counts=Counter();mdcounts=Counter();logical=hashlib.sha256();total_length=0;old_removed=0
    for ordinal,cid,origin,cohort,pkey,rowsha,length,offset,size in db.execute('SELECT *FROM selected ORDER BY ordinal'):
        assert cid not in seen and 0<size<=64*1024**2;seen.add(cid)
        h=handles[origin];h.seek(offset);row=json.loads(h.read(size));k=key(row['text'])
        assert row['chunk_id']==cid and expected[k]==(cid,cohort,original(row)) and rowsha==original(row)
        assert physical[(origin,cid)]==(row['doc_id'],row['split'],row['source_id'],length)
        row['consolidation_source_run']=cohort
        assert sha([row.get(field)for field in ('record_id','doc_id','doc_version','source_id','source_hash','rights_decision_ref','split','split_group_id','consolidation_source_run')])==pkey
        metadata=json.loads(zlib.decompress(db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()[0]))
        source,version,payloadsha=parent(references[cohort]['path'],row['record_id']);text=source['content']['text']
        assert source['record_id']==row['record_id']and source['doc_id']==row['doc_id']and source['source_hash']==row['source_hash']and version==row['doc_version']
        assert 0<=row['char_start']<row['char_end']<=len(text)and text[row['char_start']:row['char_end']]==row['text']
        assert metadata['parent_chars']==len(text)and metadata['parent_payload_sha256']==payloadsha and metadata['parent_record_id']==row['record_id']and metadata['parent_reference']==references[cohort]
        for field in ('language','crop','region','growth_stage','validity','applicable_conditions'):
            value=source['metadata'].get(field)
            if value in (None,'',[],{}):value=None
            assert metadata['fields'][field]==value
            assert metadata['field_states'][field]==('parent_metadata_inherited_unvalidated'if value is not None else'not_recorded_in_frozen_parent_metadata')
            assert field not in row or row[field]==value
            row[field]=value;mdcounts[field+'_known'if value is not None else field+'_null']+=1
        row['context_metadata_provenance']={name:value for name,value in metadata.items()if name not in ('fields','parent_chars')}
        logical.update((json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n').encode())
        tokens=Counter(tokenizer.tokenize(row['text']));assert sum(tokens.values())==length
        relevant={term:tokens[term]for term in all_terms if tokens[term]};df.update(relevant.keys())
        for q in queries:
            subset={term:tf for term,tf in relevant.items()if term in terms[q]}
            if subset:query_rows[q].append((cid,length,subset))
        total_length+=length;counts[cohort]+=1
        if ordinal%10000==0:print('independent source/parent/field/token rows',ordinal,flush=True)
    assert seen=={v[0]for v in expected.values()}and logical.hexdigest()==m['corpus_sha256']and total_length==m['total_selected_token_length']
    assert dict(counts)==m['retained_by_cohort']and dict(mdcounts)==m['metadata_counts']
    actual_checks=[];view=View(root,m,base)
    for q in queries:
        scored=[];avg=total_length/len(expected)
        for cid,length,values in query_rows[q]:
            score=sum(math.log(1+(len(expected)-df[term]+.5)/(df[term]+.5))*tf*(params['k1']+1)/(tf+params['k1']*(1-params['b']+params['b']*length/avg))for term,tf in values.items())
            scored.append((cid,score))
        oracle=sorted(scored,key=lambda x:(-x[1],x[0]))[:5];actual=view.search(q,5)
        assert [r['chunk_id']for r in actual]==[cid for cid,_ in oracle]
        assert all(abs(r['score']-expected_score)<1e-10 for r,(_,expected_score)in zip(actual,oracle))
        actual_checks.append(dict(query=q,top5_ids=[cid for cid,_ in oracle],full_selected_text_oracle_equal=True))
    removed=[]
    for row in rows(root/m['index_sources'][0]['corpus_path']):
        if row['chunk_id']not in seen:removed.append(row['chunk_id'])
    assert not out.exists()
    report=dict(schema_version='frozen-selection-index-independent-audit-v1',status='passed',at=now(),run_id=run,
        consumption_sha256=msha,corpus_sha256=m['corpus_sha256'],config_sha256=m['config_sha256'],index_eligible_chunks=len(expected),
        complete_selection_independently_reconstructed=True,all_original_fields_preserved=True,all_actual_index_members_verified=True,
        all_parent_metadata_and_child_spans_verified=True,logical_corpus_hash_verified=True,selected_context_membership_verified=True,
        all_selected_token_lengths_compared_to_actual_docs=True,actual_query_top5_compared_to_full_selected_text_oracle=actual_checks,
        metadata_counts=dict(mdcounts),retained_by_cohort=dict(counts),removed_from_previous_active_index=len(removed),
        new_selected_physical_leaf_records=db.execute('SELECT count(*)FROM selected WHERE origin>0').fetchone()[0],
        script_sha256=script_sha,lexical_source_bindings_independently_verified=True,formal_R1=0,formal_R3=0,formal_R4=0,
        structural_scope_reference_verification=structural_proof,
        wiki_section_reference_verification=wiki_proof,
        scope='All selected original rows, actual BM25 documents, byte pointers, frozen parents and nullable metadata checked; exact-key rather than per-row graph independently reconstructs complete exact/family/observed-edge selection. Two real queries equal an oracle over every selected original text. Query equality is not independent agronomic Hit@5, semantic recall, factual or formal acceptance. All existing frozen source permissions/splits preserved.')
    view.close();db.close();parent.cache_clear()
    for h in handles.values():h.close()
    for d in parent_connections.values():d.close()
    for i in indices:i.close()
    assert file_hash(mp)==msha and file_hash(base/'selection.sqlite')==m['selection_sha256']
    for ref in m['dependencies']:assert file_hash(root/ref['path'])==ref['sha256']
    for ref in scope_raw_refs:assert file_hash(root/ref['path'])==ref['sha256']
    assert file_hash(Path(__file__))==script_sha
    atomic_json(out,report);return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--config',type=Path,required=True)
    ap.add_argument('--run-id',required=True);ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args();print(json.dumps(audit(args.root,args.config,args.run_id,args.output),ensure_ascii=False,indent=2))
