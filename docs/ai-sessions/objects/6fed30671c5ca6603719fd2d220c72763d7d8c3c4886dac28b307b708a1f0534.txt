"""Import real source-bound relevance/answerability reviews without inventing gold."""
import json,re
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
from .data_completion import binding,dump,verify_binding,review_verdict
from .retrieval_annotation_pool import item_signature

VERSION='controlled-consultation-review-import-v1'


def import_reviews(root,pool_manifest,reviews,roster,run_id):
    root=Path(root).resolve();pool_manifest=Path(pool_manifest).resolve();reviews=Path(reviews).resolve();roster=Path(roster).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid consultation review run')
    dest=root/'data/processed/retrieval-annotation-reviews'/run_id
    if dest.exists():raise FileExistsError('immutable review import exists')
    pm=json.loads(pool_manifest.read_text());refs=[binding(root,p)for p in (pool_manifest,reviews,roster,Path(__file__))]
    for ref in pm['inputs']+pm['outputs']:verify_binding(root,ref)
    dependencies=[]
    for manifest_ref in (pm['query_manifest'],pm['source_manifest']):
        verify_binding(root,manifest_ref);child=json.loads((root/manifest_ref['path']).read_text());dependencies.extend(child['inputs'])
        dependencies.extend(child.get('outputs',[]))
        if 'queries'in child:dependencies.extend([child['queries'],child['report']])
    for ref in dependencies:verify_binding(root,ref)
    targets={};queries={};evidence={}
    for suffix,kind in [('/query-review.jsonl','query'),('/evidence-review.jsonl','evidence')]:
        ref=next(r for r in pm['outputs']if r['path'].endswith(suffix))
        with (root/ref['path']).open()as source:
            for line in source:
                row=json.loads(line);key=row['query']['query_id']if kind=='query'else row['annotation_id']
                if (kind,key)in targets or item_signature(row)!=row['item_sha256']:raise ValueError('duplicate or changed annotation target')
                if kind=='evidence'and row['record']['split']!=row['source_split']:raise ValueError('evidence original split does not match annotation scope')
                targets[kind,key]=row
                (queries if kind=='query'else evidence)[key]=row
    obj=json.loads(roster.read_text());people=obj['people']
    if type(obj.get('synthetic'))is not bool or not isinstance(people,dict):raise ValueError('controlled roster must declare synthetic and people')
    for person in people.values():
        if person.get('role')!='domain_expert':raise ValueError('reviewer is not an authorized domain expert')
        for field in ('authorization_evidence','independent_identity_ref'):
            if not person.get(field):raise ValueError('independent controlled reviewer identity and authorization required')
            verify_binding(root,person[field]);refs.append(person[field])
    grouped=defaultdict(list)
    with reviews.open()as source:
        for line in source:
            row=json.loads(line);kind=row['target_type'];key=row['target_id'];target=targets.get((kind,key))
            if target is None:raise ValueError('review refers to unknown query/evidence target')
            when=datetime.fromisoformat(row.get('reviewed_at',''))
            if when.tzinfo is None or when>datetime.now(when.tzinfo):raise ValueError('review requires a past timezone-aware timestamp')
            if row.get('item_sha256')!=target['item_sha256']:raise ValueError('review target version differs')
            if row.get('decision')=='accept':
                if kind=='query':
                    if type(row.get('answerable'))is not bool or type(row.get('independence_approved'))is not bool:raise ValueError('accepted query requires real boolean answerability/independence')
                    if not row.get('outside_pool_search_record'):raise ValueError('outside-pool search record required; pool absence is not unanswerability')
                    verify_binding(root,row['outside_pool_search_record']);refs.append(row['outside_pool_search_record'])
                else:
                    grade=row.get('relevance')
                    if type(grade)is not int or grade not in (0,1,2):raise ValueError('relevance must be an actual 0/1/2 integer, never null/bool/string')
                    if grade>0:
                        span=row.get('evidence_span');text=target['record']['text']
                        if not isinstance(span,list)or len(span)!=2 or any(type(n)is not int for n in span)or not 0<=span[0]<span[1]<=len(text)or row.get('evidence_quote')!=text[span[0]:span[1]]:raise ValueError('positive judgment lacks exact original chunk evidence span')
            grouped[kind,key].append(row)
    states={};labels={};counts=Counter();result=[]
    for (kind,key),target in targets.items():
        q=target['query'];rows=grouped[kind,key];status=review_verdict(dict(pesticide_safety=q['pesticide_safety']),rows,people,target['item_sha256'])
        if status=='expert_verified':
            values={(r['answerable'],r['independence_approved'])for r in rows}if kind=='query'else{r['relevance']for r in rows}
            if len(values)!=1:status='pending_adjudication'
            else:
                value=next(iter(values));labels[kind,key]=value
                if kind=='query'and not value[1]:status='quarantine_independence'
        states[kind,key]=status;counts[kind+'_'+status]+=1;result.append(dict(target_type=kind,target_id=key,item_sha256=target['item_sha256'],review_status=status,reviews=rows))
    qresults=[];qrels=[]
    for qid,target in queries.items():
        q=target['query'];state=states['query',qid];members=[aid for aid in target['pooled_annotation_ids']]
        if any(('evidence',aid)not in states for aid in members):raise ValueError('query refers to missing pooled annotation')
        if any(evidence[aid]['query_id']!=qid or evidence[aid]['query_sha256']!=target['query_sha256']or evidence[aid]['source_split']!=q['split']for aid in members):raise ValueError('pooled evidence belongs to another query/split')
        if state=='expert_verified':
            if any(states['evidence',aid]!='expert_verified'for aid in members):state='pending_pool_judgments'
            else:
                answerable,_=labels['query',qid];positive=[aid for aid in members if labels['evidence',aid]>0]
                if answerable and not positive:state='pending_positive_evidence'
                elif not answerable and positive:state='pending_adjudication'
                else:
                    for aid in members:
                        if answerable:qrels.append(dict(query_id=qid,chunk_id=evidence[aid]['record']['chunk_id'],relevance=labels['evidence',aid],source_split=q['split'],review_status='source_reviewed_quality_still_pending'))
        qresults.append(dict(query_id=qid,query_sha256=q['query_sha256'],split=q['split'],review_status=state,answerable=labels.get(('query',qid),(None,None))[0]if state=='expert_verified'else None,formal_R2_eligible=False))
    ready=sum(r['review_status']=='expert_verified'for r in qresults)
    for ref in refs+pm['inputs']+pm['outputs']+dependencies:verify_binding(root,ref)
    dest.mkdir(parents=True,exist_ok=False)
    with (dest/'target-results.jsonl').open('x',encoding='utf-8')as out:
        for row in result:out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    dump(dest/'query-results.json',qresults)
    with (dest/'reviewed-qrels.jsonl').open('x',encoding='utf-8')as out:
        for row in qrels:out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    report=dict(schema_version=VERSION,status='reviewed_annotation_only'if ready==len(queries)else'pending_expert_review',target_counts=dict(counts),query_candidates=len(queries),reviewed_queries=ready,pending_queries=len(queries)-ready,reviewed_qrel_rows=len(qrels),synthetic_review_inputs=obj['synthetic'],formal_R2_eligible=False,hit_at_5=None,confidence_interval=None,
                limitations=['Roster hashes do not by themselves establish human identity or competence; independently controlled records still required.','No majority-vote adjudication, null-to-zero conversion, missing-pool-label omission or top10 absence as proof of unanswerability.','Source quality remains unqualified: reviewed annotation, if any, is not a formal R2 export or result. Candidate dev/test split is retained.'])
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,inputs=refs,pool_manifest=binding(root,pool_manifest),outputs=[binding(root,p)for p in (dest/'target-results.jsonl',dest/'query-results.json',dest/'reviewed-qrels.jsonl',dest/'report.json')],formal_R2_eligible=False))
    return report
