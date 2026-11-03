"""Replay annotation source splits and packets; never compute unreviewed Hit@5."""
import argparse,json,math,sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.source_integrity import active_integrity_view
from raed_agritrust.retrieval_annotation_scope import open_annotation_view
from raed_agritrust.text import CjkBigramTokenizer
import sqlite3


def lines(path):
    with path.open()as f:return [json.loads(line)for line in f]


def run(root,pool_manifest,output):
    root=Path(root).resolve();pool_manifest=Path(pool_manifest).resolve();out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    pm=json.loads(pool_manifest.read_text());sm=json.loads((root/pm['source_manifest']['path']).read_text());qm=json.loads((root/pm['query_manifest']['path']).read_text())
    refs=[binding(root,pool_manifest),binding(root,Path(__file__))]+pm['inputs']+pm['outputs']+sm['inputs']+sm['outputs']+qm['inputs']+[qm['queries'],qm['report']]
    for ref in refs:verify_binding(root,ref)
    scope_db=root/next(r['path']for r in sm['outputs']if r['path'].endswith('/members.sqlite'))
    db=sqlite3.connect(scope_db.as_uri()+'?mode=ro',uri=True)
    members={r[0]:r for r in db.execute('SELECT cid,pkey,row_sha,doc_id,family,split,doc_version,text_sha,index_rights_ref,quality_evidence_ref,length FROM members')};db.close()
    old=lines(root/'data/eval/r4-evalset-20261031-01/items.jsonl');reserved={r['source_family']for r in old}
    old_queries=json.loads((root/'data/processed/retrieval-review/retrieval-review-20261103-01/queries.json').read_text())
    query_rows=lines(root/qm['queries']['path']);queries={q['query_id']:q for q in query_rows}
    for q in old_queries:
        if queries[q['query_id']]['question']!=q['question']or queries[q['query_id']]['split']!='dev':raise ValueError('old dev query changed or promoted')
    paths={Path(r['path']).name:root/r['path']for r in pm['outputs']}
    packet=lines(paths['evidence-review.jsonl']);qpacket=lines(paths['query-review.jsonl']);contexts={r['context_id']:r for r in lines(paths['contexts.jsonl'])};trace=lines(paths['pool-trace.jsonl'])
    if len({r['annotation_id']for r in packet})!=len(packet)or len(qpacket)!=len(queries):raise ValueError('duplicate/incomplete packets')
    byqid=defaultdict(list);seen=set();totals=Counter();original_splits=Counter();tokenizer=CjkBigramTokenizer();probes={};stats={};oracle_rows=defaultdict(list)
    for split in ('dev','test'):
        for language in ('zh','en'):
            q=next(q for q in query_rows if q['split']==split and q['language']==language);probes[q['query_id']]=q;stats[q['query_id']]=dict(terms=set(tokenizer.tokenize(q['question'])),df=Counter())
    raw=active_integrity_view(root)
    try:
        for n,(cid,pkey,sha,length)in enumerate(raw.db.execute('SELECT cid,pkey,row_sha,length FROM selected ORDER BY ordinal'),1):
            row=raw.get(cid);split=row['split'];original_splits[split]+=1
            expected=split in ('dev','test')and not(split=='dev'and row['source_family']in reserved)
            if expected!=(cid in members):raise ValueError('full original-row source membership differs')
            if expected:
                actual=(cid,pkey,sha,row['doc_id'],row['source_family'],split,row['doc_version'],row['text_sha256'],row['rights_decision_ref'],None,length)
                if actual!=members[cid]or text_hash(row['text'])!=row['text_sha256']:raise ValueError('member identity/split/rights/text drift')
                seen.add(cid);totals[split+'_chunks']+=1;totals[split+'_length']+=length
                tokens=Counter(tokenizer.tokenize(row['text']))
                if sum(tokens.values())!=length:raise ValueError('original text token length differs from scoped BM25 stats')
                for qid,q in probes.items():
                    if q['split']!=split:continue
                    tf={term:tokens[term]for term in stats[qid]['terms']if tokens[term]};stats[qid]['df'].update(tf.keys());oracle_rows[qid].append((cid,length,tf))
            if n%100000==0:print('independent original source scan',n,flush=True)
        if len(seen)!=len(members):raise ValueError('foreign annotation member')
    finally:raw.close()
    probe_reports=[]
    for split in ('dev','test'):
        view=open_annotation_view(root,pm['source_manifest'],split)
        try:
            if view.n!=totals[split+'_chunks']or view.total_length!=totals[split+'_length']:raise ValueError('scoped N/length differ')
            for qid,q in probes.items():
                if q['split']!=split:continue
                avg=view.total_length/view.n;scores=[]
                for cid,length,tf in oracle_rows[qid]:
                    score=sum(math.log(1+(view.n-stats[qid]['df'][term]+.5)/(stats[qid]['df'][term]+.5))*freq*2.2/(freq+1.2*(.25+.75*length/avg))for term,freq in tf.items())
                    if score:scores.append((cid,score))
                expected=sorted(scores,key=lambda r:(-r[1],r[0]))[:10];hits=view.search(q['question'],10)
                if [r['chunk_id']for r in hits]!=[r[0]for r in expected]or any(not math.isclose(r['score'],e[1],rel_tol=1e-12,abs_tol=1e-12)for r,e in zip(hits,expected)):raise ValueError('independent scoped BM25 oracle differs')
                probe_reports.append(dict(query_id=qid,split=split,language=q['language'],hits=len(hits),ids_scores_equal=True,source_text_token_statistics=True))
            for row in packet:
                if row['source_split']!=split:continue
                if digest({k:v for k,v in row.items()if k not in ('review','item_sha256')})!=row['item_sha256']:raise ValueError('packet signature changed')
                record=row['record'];q=queries[row['query_id']]
                if record!=view.get(record['chunk_id'])or q!=row['query']or q['query_sha256']!=row['query_sha256']or q['split']!=record['split']or any(row['review'].values())or 'rank'in row or 'score'in row:raise ValueError('unbound, nonblind or prelabelled evidence packet')
                ctx=contexts[row['context_id']]
                if digest(ctx['context'])!=row['context_sha256']or ctx['source_split']!=split:raise ValueError('context hash/split differs')
                # The first item for each parent provides the same source context;
                # request_chunk_id may differ, so compare segments and parent binding.
                current=view.context(record['chunk_id'])
                for key in ('segments','parent_reference','parent_record_id'):
                    if key in current and current[key]!=ctx['context'].get(key):raise ValueError('context source segments differ')
                byqid[q['query_id']].append(row['annotation_id'])
        finally:view.close()
    if len(contexts)!=len({r['context_id']for r in packet}):raise ValueError('unreferenced or missing context')
    for row in qpacket:
        q=row['query'];qid=q['query_id']
        if q!=queries[qid]or q['answerable']is not None or set(row['pooled_annotation_ids'])!=set(byqid[qid])or len(byqid[qid])!=15 or any(row['review'].values())or digest({k:v for k,v in row.items()if k not in ('review','item_sha256')})!=row['item_sha256']:raise ValueError('query target incomplete, changed or prelabelled')
        entries=[r for r in trace if r['query_id']==qid]
        if Counter(r['channel']for r in entries)!=dict(bm25=10,nonranked_random_outside_top10=5)or len({r['chunk_id']for r in entries})!=15:raise ValueError('pool trace channels or membership differ')
        if {r['chunk_id']for r in entries}!={r['record']['chunk_id']for r in packet if r['query_id']==qid}:raise ValueError('packet and trace membership differ')
    for ref in refs:verify_binding(root,ref)
    report=dict(schema_version='independent-consultation-annotation-audit-v1',status='passed',original_source_rows_scanned=sum(original_splits.values()),original_splits=dict(original_splits),annotation_members_checked=len(seen),scope_counts=dict(totals),relationships_checked=len(packet),queries_checked=len(queries),contexts_checked=len(contexts),bm25_scalar_probes=probe_reports,query_splits=dict(Counter(q['split']for q in query_rows)),trace_channels=dict(Counter(r['channel']for r in trace)),historical_dev_questions_unchanged=len(old_queries),unlabelled_evidence_relations=len(packet),expert_qrels=0,formal_R2_queries=0,hit_at_5=None,confidence_interval=None,limitation='Mechanical source/split/span/context/DF checks only. Four scalar ranking probes do not establish query independence, relevance, semantic duplicate recall, corpus quality or R2 accuracy.')
    dump(out/'report.json',report);dump(out/'manifest.json',dict(schema_version=report['schema_version'],inputs=refs,report=binding(root,out/'report.json'),formal_R2_eligible=False));return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--pool-manifest',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(json.dumps(run(a.root,a.pool_manifest,a.output),ensure_ascii=False))
