"""Source-bound rank-blind candidate packets; no automatic relevance labels."""
import json,re
from collections import Counter
from pathlib import Path
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import digest
from .consultation_queries import query_signature
from .retrieval_annotation_scope import open_annotation_view

VERSION='consultation-annotation-pool-v2'


def item_signature(row):
    return digest({k:v for k,v in row.items()if k not in ('review','item_sha256')})


def build(root,query_manifest,source_manifest,run_id):
    root=Path(root).resolve();query_manifest=Path(query_manifest).resolve();source_manifest=Path(source_manifest).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid consultation pool ID')
    dest=root/'data/processed/retrieval-review'/run_id;dest.mkdir(parents=True,exist_ok=False)
    qm=json.loads(query_manifest.read_text());sm=json.loads(source_manifest.read_text());qref=binding(root,query_manifest);sref=binding(root,source_manifest);plan=json.loads((root/qm['annotation_plan']['path']).read_text())
    if plan.get('source_scope')!='original_role_title_integrity_dev_and_test_separate_no_train':raise ValueError('separate source dev/test annotation plan required')
    for ref in qm['inputs']+[qm['queries'],qm['report']]+sm['inputs']+sm['outputs']:verify_binding(root,ref)
    with (root/qm['queries']['path']).open()as source:queries=[json.loads(line)for line in source]
    for q in queries:
        if q['query_sha256']!=query_signature(q)or q['answerable']is not None or q['independence_status']!='pending_real_review':raise ValueError('query candidate changed or already misrepresented as gold')
    refs=[qref,sref,binding(root,Path(__file__))];counts=Counter();source_counts={};contexts={};seen=set();trace=dest/'pool-trace.jsonl';packet=dest/'evidence-review.jsonl';context_path=dest/'contexts.jsonl';query_path=dest/'query-review.jsonl'
    with trace.open('x',encoding='utf-8')as traced,packet.open('x',encoding='utf-8')as out,context_path.open('x',encoding='utf-8')as ctxout,query_path.open('x',encoding='utf-8')as qout:
        for split in ('dev','test'):
            view=open_annotation_view(root,sref,split)
            try:
                source_counts[split]=dict(chunks=view.n,token_length=view.total_length)
                for q in queries:
                    if q['split']!=split:continue
                    hits=view.search(q['question'],plan['bm25_top_k']);hitids=[r['chunk_id']for r in hits]
                    view.db.create_function('annotation_rank',1,lambda cid:digest([plan['random_seed'],q['query_id'],cid]))
                    notin=' AND cid NOT IN ('+','.join('?'for _ in hitids)+')'if hitids else''
                    random_ids=[cid for cid, in view.db.execute('SELECT cid FROM selected WHERE 1=1'+notin+' ORDER BY annotation_rank(cid),cid LIMIT ?',tuple(hitids)+ (plan['random_outside_top_k'],))]
                    members={r['chunk_id']:r['record']for r in hits};members.update({cid:view.get(cid)for cid in random_ids});ids=[]
                    for rank,hit in enumerate(hits,1):traced.write(json.dumps(dict(query_id=q['query_id'],query_sha256=q['query_sha256'],source_split=split,channel='bm25',rank=rank,score=hit['score'],chunk_id=hit['chunk_id']),sort_keys=True)+'\n')
                    for cid in random_ids:traced.write(json.dumps(dict(query_id=q['query_id'],query_sha256=q['query_sha256'],source_split=split,channel='nonranked_random_outside_top10',rank=None,score=None,chunk_id=cid),sort_keys=True)+'\n')
                    ordered=sorted(members,key=lambda cid:digest([plan['random_seed'],'blind-order',q['query_id'],cid]))
                    for cid in ordered:
                        record=members[cid]
                        if record['split']!=split:raise ValueError('query evidence source split mismatch')
                        md=record['context_metadata_provenance'];context_id=digest([sref['sha256'],split,md['parent_reference'],md['parent_record_id']])
                        if context_id not in contexts:
                            context=view.context(cid);ctxout.write(json.dumps(dict(context_id=context_id,source_split=split,context=context),ensure_ascii=False,sort_keys=True)+'\n');contexts[context_id]=digest(context)
                        aid=digest([q['query_sha256'],cid,record['text_sha256'],sref['sha256']])
                        if aid in seen:raise ValueError('duplicate annotation record')
                        seen.add(aid);ids.append(aid)
                        row=dict(annotation_id=aid,query_id=q['query_id'],query_sha256=q['query_sha256'],query=q,source_split=split,source_scope_manifest=sref,record=record,context_id=context_id,context_sha256=contexts[context_id],formal_R2_eligible=False,
                                 review=dict(relevance=None,basis=None,evidence_span=None,evidence_quote=None,reviewer=None,reviewed_at=None))
                        row['item_sha256']=item_signature(row);out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n');counts[split+'_relationships']+=1
                    qrow=dict(query=q,query_sha256=q['query_sha256'],pooled_annotation_ids=ids,required_reviewers=plan['pesticide_safety_reviewers']if q['pesticide_safety']else plan['non_safety_reviewers'],source_scope_manifest=sref,source_split=split,
                              review=dict(answerable=None,independence_approved=None,outside_pool_search_record=None,basis=None,reviewer=None,reviewed_at=None),formal_R2_eligible=False)
                    qrow['item_sha256']=item_signature(qrow);qout.write(json.dumps(qrow,ensure_ascii=False,sort_keys=True)+'\n');counts[split+'_queries']+=1
                    print('annotation pooled',q['query_id'],len(members),'source',split,flush=True)
            finally:view.close()
    for ref in refs+qm['inputs']+[qm['queries'],qm['report']]+sm['inputs']+sm['outputs']:verify_binding(root,ref)
    report=dict(schema_version=VERSION,status='complete_annotation_candidates',counts=dict(counts),source_scopes=source_counts,unique_contexts=len(contexts),expert_qrels=0,formal_R2_queries=0,hit_at_5=None,confidence_interval=None,rank_blind_packet=True,
                limitations=['Current candidate corpus remains unqualified; formal evaluation-index gate is closed.','Single BM25 top10 plus five deterministic random nonranked audit examples is incomplete; manual outside-pool search remains required.','No relevance or answerability inferred from rank, random sampling, lack of hits or missing labels. All query independence and source relevance pending real review.','Constructed held-out questions are not real farmer logs, R4 cloze questions, gold qrels or formal R2 results.'])
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,query_manifest=qref,source_manifest=sref,annotation_plan=qm['annotation_plan'],inputs=refs,outputs=[binding(root,p)for p in (trace,packet,context_path,query_path,dest/'report.json')],formal_R2_eligible=False))
    return report
