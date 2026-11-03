"""Independently replay membership/literals and SQL-gated scoring, then activate."""
import argparse,json,math,re,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.source_integrity import IntegrityView
from raed_agritrust.selection_view import View,verify,unpack
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,text_hash,file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.data_pipeline import jats,wiki_plaintext
from raed_agritrust.short_context import METADATA,CITATION
from raed_agritrust.text import CjkBigramTokenizer


def run(root,release,output,activate=False,expected_active_sha='',previous_release=None):
    root=Path(root).resolve();release=Path(release).resolve();output=Path(output).resolve()
    if output.exists()or not output.parent.is_dir():raise ValueError('new validation output and existing controlled parent required')
    if not output.is_relative_to(root/'data/interim'):raise ValueError('validation output must be under controlled interim')
    active_path=root/'data/manifests/active-source-integrity.json';active_before=active_path.read_bytes()if active_path.exists()else None
    if activate and ((active_before is not None and file_hash(active_path)!=expected_active_sha)or(active_before is None and expected_active_sha)):raise ValueError('explicit matching previous active pointer SHA required for update')
    im=json.loads((release/'manifest.json').read_text());report=json.loads((release/'report.json').read_text());iref=binding(root,release/'manifest.json');inputs=[binding(root,Path(__file__)),iref]
    for ref in im['inputs']+im['outputs']:verify_binding(root,ref)
    identical={}
    if previous_release:
        prior_path=Path(previous_release).resolve();prior=json.loads((prior_path/'manifest.json').read_text());inputs.append(binding(root,prior_path/'manifest.json'))
        for suffix in ('/flags.sqlite','/flagged.jsonl','/checked.jsonl'):
            old=next(r for r in prior['outputs']if r['path'].endswith(suffix));new=next(r for r in im['outputs']if r['path'].endswith(suffix));verify_binding(root,old)
            if old['sha256']!=new['sha256']:raise ValueError('equivalent source-integrity revision changed dataset bytes')
            identical[suffix]=True
    pointers=[root/'data/manifests'/name for name in ('active-consolidated-index.json','active-evidence-roles.json','active-title-review.json')];saved=[p.read_bytes()for p in pointers];ptr,rptr,tptr=map(json.loads,saved)
    m=json.loads(verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256'])).read_text());base=root/'data/processed/acquisition-release'/ptr['run_id'];rm=json.loads(verify(root,rptr['manifest']).read_text());tm=json.loads(verify(root,tptr['manifest']).read_text())
    policy_ref=next(r for r in im['inputs']if r['path'].startswith('configs/data-quality/'));cfg=json.loads((root/policy_ref['path']).read_text());patterns=[re.compile(p)for p in cfg['numeric_patterns']]
    refs={suffix:next(r for r in im['outputs']if r['path'].endswith(suffix))for suffix in ('/flags.sqlite','/flagged.jsonl','/checked.jsonl')};flags={}
    with (root/refs['/flagged.jsonl']['path']).open()as source:
        for line in source:
            row=json.loads(line)
            if row['chunk_id']in flags:raise ValueError('duplicate flagged ID')
            flags[row['chunk_id']]=row
    role_ref=next(r for r in rm['outputs']if r['path'].endswith('/roles.sqlite'));topic_ref=next(r for r in tm['outputs']if r['path'].endswith('/topics.sqlite'));db=sqlite3.connect(':memory:')
    for alias,path in [('frozen',base/'selection.sqlite'),('roles',verify(root,role_ref)),('topics',verify(root,topic_ref)),('quality',verify(root,refs['/flags.sqlite']))]:db.execute('ATTACH DATABASE ? AS '+alias,(path.as_uri()+'?mode=ro',))
    table={cid:(pkey,sha,decision)for cid,pkey,sha,decision in db.execute('SELECT * FROM quality.flags')}
    if set(table)!=set(flags):raise ValueError('flag ledger/database membership differs')
    view=View(root,m,base);counts=Counter();reasons=Counter();dbs={};seen=set();raws={};wiki_parents=set()
    def database(ref):
        if ref['path']not in dbs:dbs[ref['path']]=sqlite3.connect(verify(root,ref).as_uri()+'?mode=ro',uri=True)
        return dbs[ref['path']]
    try:
        with (root/refs['/checked.jsonl']['path']).open()as checks:
            query='SELECT s.cid,s.pkey,s.row_sha,t.blocked FROM frozen.selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE r.r1_candidate=1 ORDER BY s.ordinal'
            for cid,pkey,row_sha,title_blocked in db.execute(query):
                chunk=view.get(cid);text=chunk['text'];is_wiki=chunk['upstream_locator']['type']=='wiki_parsed_prose';expected=[];folded=' '.join(text.split())
                for reason,rule in [('publication_declaration_only',METADATA),('citation_or_link_only',CITATION)]:
                    if rule.fullmatch(folded):expected.append((reason,[0,len(text)],text,None))
                if is_wiki:
                    for i,rule in enumerate(patterns):expected.extend(('suspect_source_numeric_transcription',list(match.span()),match.group(),i)for match in rule.finditer(text))
                line=checks.readline()
                if not line or json.loads(line)!=[cid,row_sha,bool(expected)]:raise ValueError('ordered scan membership or independent literal decision differs')
                counts.update(scanned_chunks=1,wiki_chunks_scanned=int(is_wiki))
                if expected:
                    r=flags[cid];seen.add(cid);a,b=chunk['char_start'],chunk['char_end'];md=chunk['context_metadata_provenance'];parent=unpack(database(md['parent_reference']).execute('SELECT payload FROM records WHERE rid=?',(md['parent_record_id'],)).fetchone()[0])
                    if table[cid]!=(pkey,row_sha,digest(r))or r['text_sha256']!=text_hash(text)or digest(parent)!=r['parent_payload_sha256']or r['parent_span']!=[a,b]or parent['content']['text'][a:b]!=text or r['doc_version']!=text_hash(parent['content']['text']):raise ValueError('flag record/source binding differs')
                    got=[(f['reason'],f['chunk_span'],f['surface'],f.get('pattern_index'))for f in r['findings']]
                    if got!=expected or r['title_already_blocked']!=bool(title_blocked)or r['numeric_repair_performed']is not False:raise ValueError('findings differ or fabricated repair')
                    if is_wiki:
                        deriv=parent['metadata']['wiki_derivation'];original=unpack(database(deriv['original_parent_ref']).execute('SELECT payload FROM records WHERE rid=?',(deriv['original_parent_record_id'],)).fetchone()[0]);source=original['content']['text'];parsed=wiki_plaintext.parse(source);wiki_parents.add(parent['record_id'])
                        if parsed['text']!=parent['content']['text']or text_hash(source)!=deriv['original_wikitext_sha256']or r['source_proof']['original_wikitext_sha256']!=text_hash(source):raise ValueError('Wiki source parser replay differs')
                        for finding in r['findings']:
                            if finding['reason']!='suspect_source_numeric_transcription':continue
                            x,y=finding['chunk_span'];left,right=a+x,a+y
                            if finding['parent_span']!=[left,right]:raise ValueError('numeric parsed coordinate mismatch')
                            cursor=0;mapping=None
                            for segment in parsed['segments']:
                                end=cursor+len(segment['text'])
                                if cursor<=left<right<=end and segment['node_kind']=='Text' and source[segment['source_start']:segment['source_end']]==segment['text']:mapping=[segment['source_start']+left-cursor,segment['source_start']+right-cursor]
                                cursor=end
                            if mapping!=finding['source_span']or source[slice(*mapping)]!=finding['surface']:raise ValueError('independent numeric source coordinate differs')
                    else:
                        loc=parent['upstream_locator'];path=verify(root,dict(path=loc['path'],sha256=parent['source_hash']));content,metadata,_,original=jats.content(jats.read(path));raws[loc['path']]=True
                        if content!=parent['content']or metadata['source_positions']!=parent['metadata']['source_positions']or text_hash(original)!=parent['original_text_hash']:raise ValueError('raw JATS replay differs')
                    counts.update(flagged_chunks=1,flagged_already_title_blocked=int(bool(title_blocked)));reasons.update({f[0]for f in expected})
                if counts['scanned_chunks']%100000==0:print('independent integrity rows',counts['scanned_chunks'],flush=True)
            if checks.readline()or seen!=set(flags):raise ValueError('extra/missing scan rows')
    finally:
        view.close()
        for connection in dbs.values():connection.close()
    if any(counts[k]!=report['counts'][k]for k in report['counts'])or dict(reasons)!=report['by_reason']:raise ValueError('independent counts differ')
    scoped=IntegrityView(root,m,base,rptr['manifest'],tptr['manifest'],iref);checks=[];context_cases=0
    try:
        clause='r.r1_candidate=1 AND t.blocked=0 AND f.cid IS NULL';joins='FROM frozen.selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey LEFT JOIN quality.flags f ON f.cid=s.cid'
        n,total=db.execute('SELECT count(*),sum(s.length) '+joins+' WHERE '+clause).fetchone()
        if (scoped.n,scoped.total_length)!=(n,total)or n!=report['remaining_candidate_chunks']:raise ValueError('scoped corpus statistics differ')
        queries=('wheat irrigation soil','耕地面积 国内生产总值','Conflict of Interest');params=m['index_sources'][0]['index_manifest'];tokenizer=CjkBigramTokenizer(include_unigrams=params['include_unigrams']);terms={q:Counter(tokenizer.tokenize(q))for q in queries};allterms=set().union(*terms.values());postings=defaultdict(dict)
        for origin,index in scoped.indexes.items():
            for shard in index.shard_paths:
                db.execute('ATTACH DATABASE ? AS physical',(shard.as_uri()+'?mode=ro',))
                for term in allterms:
                    sql='''SELECT p.chunk_id,p.tf,p.length,s.length FROM physical.postings p JOIN frozen.selected s ON s.cid=p.chunk_id AND s.origin=? JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey LEFT JOIN quality.flags f ON f.cid=s.cid WHERE p.term=? AND '''+clause
                    for cid,tf,length,frozen_length in db.execute(sql,(origin,term)):
                        if length!=frozen_length or cid in postings[term]:raise ValueError('physical posting differs/duplicated')
                        postings[term][cid]=(tf,length)
                db.execute('DETACH DATABASE physical')
        for query in queries:
            scores=defaultdict(float)
            if n:
                avg=total/n
                for term in terms[query]:
                    df=len(postings[term]);idf=math.log(1+(n-df+.5)/(df+.5))
                    for cid,(tf,length)in postings[term].items():scores[cid]+=idf*tf*(params['k1']+1)/(tf+params['k1']*(1-params['b']+params['b']*length/avg))
            expected=sorted(scores.items(),key=lambda x:(-x[1],x[0]))[:5];actual=scoped.search(query,5)
            if [r['chunk_id']for r in actual]!=[cid for cid,_ in expected]or any(abs(r['score']-score)>1e-10 for r,(_,score)in zip(actual,expected)):raise ValueError('independent SQL BM25 differs')
            checks.append(dict(query=query,top5_ids=[cid for cid,_ in expected],independent_sql_posting_oracle_equal=True))
        for cid in flags:
            for method in (scoped.get,scoped.context):
                try:method(cid)
                except ValueError:pass
                else:raise ValueError('flagged source entered default read scope')
        for pkey in {r['parent_key']for r in flags.values()}:
            sibling=db.execute('SELECT s.cid '+joins+' WHERE '+clause+' AND s.pkey=? LIMIT 1',(pkey,)).fetchone()
            if sibling:
                context=scoped.context(sibling[0])
                if set(context['chunk_ids'])&set(flags)or context['source_complete']:raise ValueError('excluded gap was filled in sibling context')
                context_cases+=1
    finally:scoped.close()
    review=IntegrityView(root,m,base,rptr['manifest'],tptr['manifest'],iref,'integrity_review')
    try:
        if review.n!=len(flags):raise ValueError('review count differs')
        for cid in flags:review.get(cid)
        if flags:review.context(next(iter(flags)))
    finally:review.close()
    r4=root/'data/eval/r4-evalset-20261031-01/items.jsonl';inputs.append(binding(root,r4));affected=[];eval_counts=Counter()
    with r4.open()as source:
        for line in source:
            r=json.loads(line);eval_counts['candidates']+=1;eval_counts['gold_present'if r['gold_evidence']else'gold_empty']+=1
            for cid in r['gold_evidence']:
                if cid in flags:affected.append(dict(item_id=r['item_id'],chunk_id=cid,required_review='source_integrity_answerability_and_gold'))
    db.close()
    for ref in im['inputs']+im['outputs']:verify_binding(root,ref)
    if [p.read_bytes()for p in pointers]!=saved:raise ValueError('source changed during independent validation')
    result=dict(schema_version='source-integrity-independent-validation-v1',status='complete',scanned_chunks=counts['scanned_chunks'],wiki_chunks_scanned=counts['wiki_chunks_scanned'],flagged_chunks=len(flags),by_reason=dict(reasons),scoped_candidates=n,scoped_token_length=total,all_ordered_ids_signatures_and_literal_decisions_replayed=True,wiki_parents_replayed=len(wiki_parents),jats_raw_files_replayed=len(raws),blocked_get_and_context_cases=len(flags),retained_sibling_context_gap_cases=context_cases,review_get_cases=len(flags),queries=checks,r4_counts=dict(eval_counts),r4_affected_gold=affected,frozen_r4_modified=False,previous_dataset_byte_identical=identical,expert_precision=None,expert_recall=None,formal_R1=0,inputs=inputs,limitation='Mechanical all-row literal replay and independent SQL member/statistic scoring; source replay uses the same frozen JATS/Wiki parser, not independent fact calibration or raw Wiki bz2 replay. No inference that unflagged candidates pass quality.')
    if activate:
        if (active_path.read_bytes()if active_path.exists()else None)!=active_before:raise ValueError('previous source review pointer changed during audit')
        atomic_json(active_path,dict(schema_version='active-source-integrity-v1',active_snapshot=m['output_id'],manifest=iref));result['activated_pointer']=binding(root,active_path)
    dump(output,result);print(json.dumps({k:result[k]for k in ('status','scanned_chunks','flagged_chunks','scoped_candidates','scoped_token_length','r4_affected_gold')}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--release',required=True);p.add_argument('--output',required=True);p.add_argument('--activate',action='store_true');p.add_argument('--expected-active-sha',default='');p.add_argument('--previous-release');a=p.parse_args();run(a.root,a.release,a.output,a.activate,a.expected_active_sha,a.previous_release)
