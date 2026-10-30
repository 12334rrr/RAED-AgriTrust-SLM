"""Independently verify emitted lexical edges and all frozen-family closures."""
from pathlib import Path
from array import array
from collections import Counter
from itertools import zip_longest
from hashlib import blake2b
import argparse,hashlib,json,re,unicodedata
from contextlib import closing
from decimal import Decimal
from raed_agritrust.selection_view import View
from raed_agritrust.data_pipeline.contract import file_hash,digest
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def audit(root,run,out):
    root=Path(root).resolve();out=Path(out).resolve()
    if not __debug__:raise RuntimeError('independent assertions require normal Python mode')
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run)or not out.is_relative_to(root/'docs/research'):raise ValueError('safe run/private output required')
    if out.exists():raise FileExistsError('immutable lexical verification exists')
    script_sha=file_hash(Path(__file__))
    mp=root/'data/manifests'/run/'consumption.json';msha=file_hash(mp);m=json.loads(mp.read_text())
    assert m['schema_version']=='global-lexical-near-audit-v1'and m['status']=='lexical_audit_complete'
    bindings=[{'path':str(mp.relative_to(root)),'sha256':msha}]
    def check(ref):
        p=(root/ref['path']).resolve();assert p.is_relative_to(root)and file_hash(p)==ref['sha256'];return p
    def actual_rows():
        if m.get('source_kind','jsonl')=='jsonl':
            ref={'path':m['corpus_path'],'sha256':m['corpus_sha256']};path=check(ref);bindings.append(ref)
            with path.open()as f:
                for line in f:yield json.loads(line)
        else:
            assert m['source_kind']=='selected_view'
            sr=m['source_view'];vm=json.loads(check(sr).read_text());bindings.append(sr)
            name=vm['output_id'];assert re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',name)
            assert vm['schema_version']=='frozen-selection-index-view-v1'and vm['status']=='ready'and vm['indexed_id_coverage']==1.0
            assert vm['corpus_sha256']==m['corpus_sha256']and m['consumption_sha256']==sr['sha256']
            selection={'path':f'data/processed/acquisition-release/{name}/selection.sqlite','sha256':vm['selection_sha256']}
            check(selection);bindings.append(selection);bindings.extend(vm['dependencies'])
            view=View(root,vm,root/'data/processed/acquisition-release'/name);logical=hashlib.sha256()
            try:
                for cid, in view.db.execute('SELECT cid FROM selected ORDER BY ordinal'):
                    row=view.get(cid);logical.update((json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n').encode());yield row
                assert logical.hexdigest()==m['corpus_sha256']
            finally:view.close()
    artifacts={Path(ref['path']).name:root/ref['path']for ref in m['artifacts']}
    for ref in m['artifacts']:assert file_hash(root/ref['path'])==ref['sha256']
    with artifacts['relations.jsonl'].open()as f:edges=[json.loads(line)for line in f]
    endpoints={e[k]for e in edges for k in ('left_chunk_id','right_chunk_id')}
    parents=array('I');ranks=array('B');bits=array('B');ids=[];ordinal={};family={};group={};texts={};members=[]

    def find(n):
        while parents[n]!=n:
            parents[n]=parents[parents[n]];n=parents[n]
        return n

    def join(a,b):
        a,b=find(a),find(b)
        if a==b:return
        if ranks[a]<ranks[b]:a,b=b,a
        parents[b]=a;bits[a]|=bits[b]
        if ranks[a]==ranks[b]:ranks[a]+=1

    pending=[]
    with closing(actual_rows())as source,artifacts['cluster-members.jsonl'].open()as member_file:
        for n,(row,member)in enumerate(zip_longest(source,map(json.loads,member_file))):
            assert row is not None and member is not None
            cid=row['chunk_id'];assert cid==member['chunk_id'] and cid not in ordinal
            assert (row['source_family'],row['split_group_id'],row['split'])==(member['source_family'],member['original_split_group_id'],member['original_split'])
            parents.append(n);ranks.append(0);bits.append({'train':1,'dev':2,'test':4}[row['split']]);ids.append(cid);ordinal[cid]=n
            for mapping,key in ((family,row['source_family']),(group,row['split_group_id'])):
                if key in mapping:join(n,mapping[key])
                else:mapping[key]=n
            if cid in endpoints:texts[cid]=row['text']
            members.append((member['lexical_family_cluster_id'],member['component_records'],member['observed_splits'],member['potential_cross_split']))
            if member['potential_cross_split']:
                pending.append({k:row.get(k)for k in ('chunk_id','doc_id','doc_version','record_id','source_id','source_hash','source_family','split','split_group_id','rights_decision_ref','quality_decision_ref','consolidation_source_run','evidence_level')})
            if n and n%100000==0:print('actual corpus/member rows verified',n,flush=True)
    assert len(ids)==m['metrics']['observed_records'] and set(texts)==endpoints

    def features(text):
        values=re.findall(r'[\u3400-\u9fff]|[^\W_]+',unicodedata.normalize('NFC',text).casefold(),re.UNICODE)
        return {tuple(values[i:i+3])for i in range(len(values)-2)}

    def profile(text):
        return (tuple(re.findall(r'[-+]?\d+(?:[.,]\d+)*\s*(?:%|[a-zA-Z²³/]+)?',text)),
                tuple(re.findall(r'不得|不能|禁止|不应|禁用|\b(?:not|never|without|must|only)\b',text,re.I)))

    cache={};signatures={}
    for cid,text in texts.items():
        fs=features(text);cache[cid]=fs
        totals=[0]*64
        for feature in fs:
            value=int.from_bytes(blake2b(json.dumps(feature,ensure_ascii=False,separators=(',',':')).encode(),digest_size=8,person=b'raed-near-v1').digest(),'big')
            for bit in range(64):totals[bit]+=1 if value&(1<<bit)else 0
        signatures[cid]=sum(1<<bit for bit,count in enumerate(totals)if count*2>len(fs))
    different=0;seen_edges=set()
    for e in edges:
        a,b=e['left_chunk_id'],e['right_chunk_id'];pair=tuple(sorted((a,b)));assert a!=b and pair not in seen_edges;seen_edges.add(pair)
        aset,bset=cache[a],cache[b];intersection=len(aset&bset);union=len(aset|bset)
        assert (intersection,union)==(e['intersection'],e['union']) and intersection*100>=int(Decimal(str(m['jaccard_threshold']))*100)*union
        assert (signatures[a]^signatures[b]).bit_count()==e['hamming_distance']<=3
        condition=profile(texts[a])!=profile(texts[b]);assert condition==e['number_or_condition_difference'];different+=int(condition)
        join(ordinal[a],ordinal[b])
    sizes=Counter();labels={}
    for n,cid in enumerate(ids):
        p=find(n);sizes[p]+=1;labels[p]=min(labels.get(p,cid),cid)
    conflict_clusters=set();conflict_rows=0
    for n,(cluster,size,splits,conflict)in enumerate(members):
        p=find(n);want=[name for name,bit in (('dev',2),('test',4),('train',1))if bits[p]&bit]
        assert cluster==digest(['global-lexical-near-audit-v1',labels[p]]) and size==sizes[p] and splits==want
        assert conflict==(len(want)>1)
        if conflict:conflict_clusters.add(cluster);conflict_rows+=1
    v=m['metrics'];assert len(sizes)==v['components'] and len(edges)==v['lexical_near_relations']
    assert different==v['relations_with_number_or_condition_difference'] and len(conflict_clusters)==v['potential_cross_split_components']
    assert conflict_rows==v['records_in_potential_cross_split_components']==len(pending)
    dest=root/'data/quarantine/near-duplicates'/run/'review-pending-members.jsonl';assert not dest.exists()
    with dest.open('x')as writer:
        for row in pending:writer.write(json.dumps(row)+'\n')
    for ref in bindings+m['artifacts']+m.get('dependencies',[]):check(ref)
    assert file_hash(Path(__file__))==script_sha
    report=dict(schema_version='lexical-relations-independent-audit-v1',at=now(),status='passed',
        audit_manifest_sha256=msha,corpus_sha256=m['corpus_sha256'],all_actual_member_fields_checked=len(ids),
        emitted_edges_independently_verified=len(edges),scalar_simhash_endpoint_signatures_verified=len(texts),
        full_family_group_edge_closure_reconstructed=True,components=len(sizes),potential_cross_split_components=len(conflict_clusters),
        records_in_potential_cross_split_components=conflict_rows,number_or_condition_difference_edges=different,
        review_pending_path=str(dest.relative_to(root)),review_pending_sha256=file_hash(dest),
        pending_by_evidence_level=dict(Counter(r['evidence_level']for r in pending)),
        script_sha256=script_sha,source_kind=m.get('source_kind','jsonl'),formal_R1=0,
        scope='All emitted edges independently checked against actual source text, scalar SimHash, 3-gram Jaccard and condition signals; every member and complete source-family/group/edge closure verified. This does not independently enumerate all radius candidates or measure semantic recall. The pending sidecar does not itself remove physical index records or change frozen splits, facts or permissions.')
    atomic_json(out,report);return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--run-id',required=True);ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args();print(json.dumps(audit(args.root,args.run_id,args.output),ensure_ascii=False,indent=2))
