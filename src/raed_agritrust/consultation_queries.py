"""Freeze honest constructed query candidates before retrieval."""
import json,re
from collections import Counter
from pathlib import Path
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import digest,question_key

VERSION='constructed-consultation-candidate-bundle-v1'


def query_signature(row):
    return digest({k:v for k,v in row.items()if k not in ('query_sha256','independence_status','answerability_status')})


def validate_queries(rows):
    ids=set();texts=set();families={}
    for row in rows:
        qid=row['query_id'];text=row['question'];key=question_key(text);family=row['query_family'];split=row['split']
        if not isinstance(qid,str)or not qid or qid in ids or not isinstance(text,str)or not 12<=len(text)<=250 or not key or key in texts:raise ValueError('duplicate or malformed consultation candidate')
        if not isinstance(family,str)or not family or split not in ('dev','test')or row['language']not in ('zh','en')or type(row['pesticide_safety'])is not bool:raise ValueError('invalid consultation family/split/language/safety')
        if family in families and families[family]!=split:raise ValueError('consultation family crosses dev/test')
        if row.get('answerable')is not None or row.get('expert_review_status')!='none':raise ValueError('draft must not fabricate answerability/expert gold')
        if any(k in row for k in ('query_sha256','independence_status','answerability_status')):raise ValueError('draft must not reuse a frozen derived query row')
        ids.add(qid);texts.add(key);families[family]=split
    if not rows:raise ValueError('query candidates empty')


def freeze(root,draft,run_id,plan):
    root=Path(root).resolve();draft=Path(draft).resolve();plan=Path(plan).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid query bundle ID')
    dest=root/'data/processed/consultation-queries'/run_id;dest.mkdir(parents=True,exist_ok=False)
    obj=json.loads(draft.read_text());rows=obj['queries'];validate_queries(rows);cfg=json.loads(plan.read_text())
    if cfg.get('schema_version')!='retrieval-annotation-plan-v1' or obj.get('real_user_consultations')is not False or obj.get('expert_gold')is not False:raise ValueError('constructed provenance/annotation plan required')
    r4=root/'data/eval/r4-evalset-20261031-01/items.jsonl';old=root/'data/processed/retrieval-review/retrieval-review-20261103-01/queries.json';refs=[binding(root,p)for p in (draft,plan,r4,old,Path(__file__))]
    oldrows={r['query_id']:r for r in json.loads(old.read_text())};forbidden=set()
    with r4.open()as source:
        for line in source:
            r=json.loads(line);forbidden.add(question_key(r['question']));forbidden.add(question_key(r['gold_answer']))
    for row in rows:
        if question_key(row['question'])in forbidden:raise ValueError('query exactly copies frozen R4 question/answer')
        if row['query_id']in oldrows and (row['question']!=oldrows[row['query_id']]['question']or row['split']!='dev'):raise ValueError('historical dev question changed or promoted to test')
    near=[]
    def shingles(text):
        text=question_key(text).casefold();return {text[n:n+5]for n in range(max(0,len(text)-4))}
    cached=[shingles(r['question'])for r in rows]
    for i,row in enumerate(rows):
        for j in range(i):
            if row['split']==rows[j]['split']:continue
            a,b=cached[i],cached[j];score=len(a&b)/len(a|b)if a|b else 0
            if score>=.25:near.append(dict(left=row['query_id'],right=rows[j]['query_id'],character_5gram_jaccard=score,status='pending_semantic_independence_review'))
    output=dest/'queries.jsonl'
    with output.open('x',encoding='utf-8')as out:
        for row in rows:out.write(json.dumps(dict(row,query_sha256=digest(row),independence_status='pending_real_review',answerability_status='pending_real_review'),ensure_ascii=False,sort_keys=True)+'\n')
    for ref in refs:verify_binding(root,ref)
    report=dict(schema_version=VERSION,status='frozen_candidate_queries',counts=dict(Counter(r['split']for r in rows)),languages=dict(Counter(r['language']for r in rows)),pesticide_safety_queries=sum(r['pesticide_safety']for r in rows),exact_r4_question_or_answer_copies=0,known_dev_questions_promoted_to_test=0,cross_split_lexical_review=near,formal_R2_queries=0,expert_qrels=0,hit_at_5=None,confidence_interval=None,limitations=['New constructed questions frozen before this bundle retrieval; writer had prior project context, not independent farmer sampling or proof of zero corpus exposure.','Exact/character overlap checks are not semantic duplicate or full corpus-copy recall calibration.','Test denotes held-out annotation candidates, not expert-approved test gold. Null answerability stays unknown.'])
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,inputs=refs,queries=binding(root,output),report=binding(root,dest/'report.json'),annotation_plan=binding(root,plan),frozen_before_pool=True,formal_R2_eligible=False))
    return report
