"""Replay literal decisions and independently join physical postings before activation.

This is a mechanical audit, never expert agricultural relevance measurement.
"""
import argparse,json,math,re,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.selection_view import verify
from raed_agritrust.topic_view import TopicView
from raed_agritrust.text import CjkBigramTokenizer


def run(root,release,packet,output,previous=None,activate=False):
    root=Path(root).resolve();release=Path(release).resolve();packet=Path(packet).resolve();output=Path(output).resolve()
    if output.exists():raise FileExistsError('immutable validation report exists')
    tm=json.loads((release/'manifest.json').read_text());pm=json.loads((packet/'manifest.json').read_text())
    refs=[binding(root,p) for p in (release/'manifest.json',packet/'manifest.json',Path(__file__))]
    for ref in tm['inputs']+tm['outputs']+pm['inputs']+pm['outputs']:verify_binding(root,ref)
    pp=root/'data/manifests/active-consolidated-index.json';rp=root/'data/manifests/active-evidence-roles.json';pbytes=pp.read_bytes();rbytes=rp.read_bytes()
    ptr=json.loads(pbytes);rptr=json.loads(rbytes);m=json.loads(verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256'])).read_text());base=root/'data/processed/acquisition-release'/ptr['run_id']
    if tm['role_manifest']!=rptr['manifest']:raise ValueError('roles changed')
    rm=json.loads(verify(root,rptr['manifest']).read_text());role=next(r for r in rm['outputs'] if r['path'].endswith('/roles.sqlite'));topics=next(r for r in tm['outputs'] if r['path'].endswith('/topics.sqlite'))
    policy_ref=next(r for r in tm['inputs'] if r['path'].startswith('configs/data-quality/'));cfg=json.loads((root/policy_ref['path']).read_text());patterns={k:[re.compile(p,re.I)for p in v]for k,v in cfg['groups'].items()}
    db=sqlite3.connect(':memory:')
    for alias,path in [('frozen',base/'selection.sqlite'),('roles',verify(root,role)),('topics',verify(root,topics))]:db.execute('ATTACH DATABASE ? AS '+alias,(path.as_uri()+'?mode=ro',))
    sql='''SELECT s.pkey,count(*),sum(s.length),r.parent_sha,t.status,t.blocked,t.title_sha,t.decision_sha FROM frozen.selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE r.r1_candidate=1 GROUP BY s.pkey'''
    expected={r[0]:r[1:]for r in db.execute(sql)};expected_parents=len(expected);statuses=defaultdict(Counter);blocked={};count=0
    evidence=next(r for r in tm['outputs'] if r['path'].endswith('/title-review.jsonl'))
    with (root/evidence['path']).open()as source:
        for line in source:
            row=json.loads(line);pkey=row['parent_key'];n,length,parent_sha,status,isblocked,title_sha,decision_sha=expected.pop(pkey)
            if (row['selected_chunks'],row['parent_payload_sha256'],row['status'],int(row['provisional_default_query_block']),row['title_sha256'],digest(row))!=(n,parent_sha,status,isblocked,title_sha,decision_sha):raise ValueError('title ledger/database mismatch')
            title=row['title']
            if text_hash(title)!=title_sha or row['policy_sha256']!=digest(cfg):raise ValueError('title/policy hash differs')
            hits={}
            for group,rules in patterns.items():
                hits[group]=[dict(pattern_index=i,title_span=list(match.span()),surface=match.group(),field_path='content.title',coordinate_system='frozen_parent_title_unicode_characters')for i,rule in enumerate(rules)for match in rule.finditer(title)]
            if hits!=row['evidence']:raise ValueError('literal evidence differs')
            medical=bool(hits['medical_outcome']) and any(hits[g]for g in ('human','clinical_design','laboratory_biomed'));interface=any(hits[g]for g in ('agricultural_context','agricultural_safety'));industrial=bool(hits['industrial_homonym'])
            block=(medical and not interface)or(industrial and not interface and not hits['food_background'])
            wanted=('clinical_food_title_review'if medical and hits['food_background']else 'clinical_title_review'if medical else 'industrial_title_review')if block else 'mixed_agricultural_interface_review'if medical or industrial else 'agricultural_title_signals_only'if interface else 'food_background_signals_only'if hits['food_background']else 'unresolved_title_scope'
            if bool(isblocked)!=bool(block)or status!=wanted:raise ValueError('independent decision differs')
            statuses[status].update(parents=1,chunks=n,token_length=length);count+=1
            if block:blocked[pkey]=n
            if count%50000==0:print('replayed title parents',count,flush=True)
    if expected or count!=expected_parents:raise ValueError('incomplete title coverage')
    report=json.loads((release/'report.json').read_text())
    if {k:dict(v)for k,v in statuses.items()}!=report['by_status']:raise ValueError('title summary differs')
    blocked_ids={cid for cid, in db.execute('SELECT s.cid FROM frozen.selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE r.r1_candidate=1 AND t.blocked=1')}
    restored={}
    if previous:
        prev=Path(previous).resolve();old=json.loads((prev/'manifest.json').read_text());ref=next(r for r in old['outputs']if r['path'].endswith('/blocked-title-review.jsonl'));verify_binding(root,ref);refs.extend([binding(root,prev/'manifest.json'),ref])
        oldblocked={r['parent_key']:r['selected_chunks']for r in map(json.loads,(root/ref['path']).read_text().splitlines())}
        if set(blocked)-oldblocked.keys():raise ValueError('revision unexpectedly adds blocks')
        restored={k:v for k,v in oldblocked.items()if k not in blocked}
    packet_ref=next(r for r in pm['outputs']if r['path'].endswith('/review.jsonl'));packet_keys=set();packet_ids=set()
    with (root/packet_ref['path']).open()as source:
        for line in source:
            row=json.loads(line);key=row['title_review']['parent_key']
            if key in packet_keys or key not in blocked or len(row['all_selected_chunk_ids'])!=blocked[key]:raise ValueError('review packet membership differs')
            if any(row['review'][k]is not None for k in ('reviewer','expertise','decision','review_record_reference'))or not row['source_declared_abstracts']:raise ValueError('invalid unreviewed packet')
            packet_keys.add(key);packet_ids.update(row['all_selected_chunk_ids'])
            for part in row['source_declared_abstracts']+row['selected_examples']:
                if text_hash(part['text'])!=part['text_sha256']or len(part['text'])!=part['parent_span'][1]-part['parent_span'][0]:raise ValueError('review text/span differs')
    if packet_keys!=set(blocked)or packet_ids!=blocked_ids:raise ValueError('packet coverage differs')
    topic_ref=binding(root,release/'manifest.json');view=TopicView(root,m,base,rptr['manifest'],topic_ref)
    try:
        n,total=db.execute('SELECT count(*),sum(s.length) FROM frozen.selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE r.r1_candidate=1 AND t.blocked=0').fetchone()
        if (n,total)!=(view.n,view.total_length)or n!=report['remaining_title_scope_candidates']:raise ValueError('scoped BM25 totals differ')
        queries=('wheat irrigation soil','diabetic patients','水稻 灌溉 土壤');params=m['index_sources'][0]['index_manifest'];tok=CjkBigramTokenizer(include_unigrams=params['include_unigrams']);terms={q:Counter(tok.tokenize(q))for q in queries};allterms=set().union(*terms.values());postings=defaultdict(dict)
        for origin,index in view.indexes.items():
            for shard in index.shard_paths:
                db.execute('ATTACH DATABASE ? AS physical',(shard.as_uri()+'?mode=ro',))
                for term in allterms:
                    query='''SELECT p.chunk_id,p.tf,p.length,s.length FROM physical.postings p JOIN frozen.selected s ON s.cid=p.chunk_id AND s.origin=? JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE p.term=? AND r.r1_candidate=1 AND t.blocked=0'''
                    for cid,tf,length,frozen_length in db.execute(query,(origin,term)):
                        if length!=frozen_length or cid in postings[term]:raise ValueError('physical posting differs/duplicated')
                        postings[term][cid]=(tf,length)
                db.execute('DETACH DATABASE physical')
        checks=[]
        for query in queries:
            scores=defaultdict(float);avg=total/n
            for term in terms[query]:
                df=len(postings[term]);idf=math.log(1+(n-df+.5)/(df+.5))
                for cid,(tf,length)in postings[term].items():scores[cid]+=idf*tf*(params['k1']+1)/(tf+params['k1']*(1-params['b']+params['b']*length/avg))
            wanted=sorted(scores.items(),key=lambda x:(-x[1],x[0]))[:5];actual=view.search(query,5)
            if [r['chunk_id']for r in actual]!=[cid for cid,_ in wanted]or any(abs(r['score']-score)>1e-10 for r,(_,score)in zip(actual,wanted)):raise ValueError('scoped BM25 oracle differs')
            checks.append(dict(query=query,top5_ids=[cid for cid,_ in wanted],independent_sql_posting_oracle_equal=True))
        for cid in blocked_ids:
            for method in (view.get,view.context):
                try:method(cid)
                except ValueError:pass
                else:raise ValueError('blocked member entered default scope')
        page,_=view.page(0,20)
        if any(r['chunk_id']in blocked_ids for r in page):raise ValueError('blocked member entered page')
    finally:view.close()
    review_view=TopicView(root,m,base,rptr['manifest'],topic_ref,'topic_review')
    try:
        if review_view.n!=len(blocked_ids):raise ValueError('review scope count differs')
        for cid in blocked_ids:review_view.get(cid)
        review_view.context(next(iter(blocked_ids)))
    finally:review_view.close()
    r4=root/'data/eval/r4-evalset-20261031-01/items.jsonl';refs.append(binding(root,r4));evalcounts=Counter();impacted=[]
    for row in map(json.loads,r4.read_text().splitlines()):
        evalcounts['candidates']+=1;gold=row['gold_evidence'];evalcounts['gold_empty'if not gold else 'gold_present']+=1
        for cid in gold:
            hit=db.execute('SELECT r.r1_candidate,t.blocked FROM frozen.selected s JOIN roles.roles r ON r.pkey=s.pkey LEFT JOIN topics.topics t ON t.pkey=s.pkey WHERE s.cid=?',(cid,)).fetchone()
            if hit is None or hit[0]!=1:raise ValueError('R4 gold is missing/or QA')
            evalcounts['gold_chunk_ids']+=1
            if hit[1]:impacted.append(dict(item_id=row['item_id'],chunk_id=cid,required_review='expert_topic_fit_and_answerability'))
    db.close()
    for ref in tm['inputs']+tm['outputs']+pm['inputs']+pm['outputs']:verify_binding(root,ref)
    if pp.read_bytes()!=pbytes or rp.read_bytes()!=rbytes:raise ValueError('active base/roles changed during audit')
    result=dict(schema_version='title-risk-independent-validation-v1',status='complete',source_title_parents=count,source_role_candidates=n+len(blocked_ids),scoped_candidates=n,scoped_token_length=total,
                blocked_parents=len(blocked),blocked_chunks=len(blocked_ids),restored_interface_parents=len(restored),restored_interface_chunks=sum(restored.values()),by_status={k:dict(v)for k,v in statuses.items()},
                all_literal_hits_offsets_and_decisions_replayed=True,all_parent_decision_hashes_joined_to_roles=True,all_review_packet_members_checked=True,blocked_get_and_context_denial_cases=len(blocked_ids),review_scope_get_cases=len(blocked_ids),queries=checks,
                r4_counts=dict(evalcounts),r4_title_flagged_gold=impacted,frozen_r4_modified=False,formal_R1=0,expert_precision=None,expert_recall=None,inputs=refs,
                limitation='Independent literal/SQL implementation over frozen source ledger and previously raw-audited postings; not independent semantic relevance, Hit@5, factual quality or expert gold. Titles do not adjudicate children; unrecognized topics remain unmeasured.')
    if activate:
        pointer=root/'data/manifests/active-title-review.json'
        if pointer.exists():raise FileExistsError('review pointer already exists; explicit update needed')
        atomic_json(pointer,dict(schema_version='active-title-review-v1',active_snapshot=m['output_id'],manifest=topic_ref));result['activated_pointer']=binding(root,pointer)
    dump(output,result);print(json.dumps({k:result[k]for k in ('status','source_title_parents','scoped_candidates','scoped_token_length','blocked_chunks','restored_interface_chunks','r4_counts','r4_title_flagged_gold')}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--release',required=True);p.add_argument('--packet',required=True);p.add_argument('--output',required=True);p.add_argument('--previous');p.add_argument('--activate',action='store_true');a=p.parse_args();run(a.root,a.release,a.packet,a.output,a.previous,a.activate)
