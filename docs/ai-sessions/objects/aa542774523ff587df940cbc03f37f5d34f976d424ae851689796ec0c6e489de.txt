"""Check every original-role chunk, replay sources for literal review findings."""
import argparse,hashlib,json,re,sqlite3,sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.source_integrity import IntegrityPolicy,VERSION
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.selection_view import View,verify,unpack
from raed_agritrust.data_pipeline import jats,wiki_plaintext
from raed_agritrust.data_pipeline.pipeline import final_record
import raed_agritrust.data_pipeline.pipeline as pipeline_module
import raed_agritrust.source_integrity as integrity_module
import raed_agritrust.short_context as short_module


def source_numeric_map(parsed,source,a,b,surface):
    offset=0
    for segment in parsed['segments']:
        end=offset+len(segment['text'])
        if offset<=a<b<=end:
            x,y=segment['source_start'],segment['source_end']
            if segment['node_kind']!='Text' or segment['text']!=source[x:y]:raise ValueError('numeric match is not a direct original Text node')
            left=x+a-offset;right=x+b-offset
            if source[left:right]!=surface:raise ValueError('numeric source mapping differs')
            return dict(source_span=[left,right],enclosing_source_span=[x,y],source_node_kind='Text',source_coordinate_system='archived_normalized_parent_wikitext_unicode_characters')
        offset=end
    raise ValueError('numeric source span is not mapped')


def run(root,run_id,policy_path):
    root=Path(root).resolve();policy_path=Path(policy_path).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid integrity review ID')
    dest=root/'data/processed/source-integrity'/run_id;dest.mkdir(parents=True,exist_ok=False)
    pointers={name:root/'data/manifests'/name for name in ('active-consolidated-index.json','active-evidence-roles.json','active-title-review.json')};saved={k:p.read_bytes()for k,p in pointers.items()};ptr,rptr,tptr=(json.loads(saved[k])for k in pointers)
    mp=verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256']));m=json.loads(mp.read_text());base=root/'data/processed/acquisition-release'/ptr['run_id'];rm=json.loads(verify(root,rptr['manifest']).read_text());tm=json.loads(verify(root,tptr['manifest']).read_text())
    if rm['source_snapshot']!=m['output_id'] or rm['selection_sha256']!=m['selection_sha256'] or tm['role_manifest']!=rptr['manifest'] or tm['active_snapshot']!=m['output_id'] or tm['selection_sha256']!=m['selection_sha256']:raise ValueError('integrity audit requires current role/title bindings')
    policy=IntegrityPolicy(json.loads(policy_path.read_text()));refs=[binding(root,p)for p in list(pointers.values())+[mp,root/rptr['manifest']['path'],root/tptr['manifest']['path'],base/'selection.sqlite',policy_path,Path(__file__),Path(integrity_module.__file__),Path(short_module.__file__),Path(jats.__file__),Path(wiki_plaintext.__file__),Path(pipeline_module.__file__)]]
    role_ref=next(r for r in rm['outputs']if r['path'].endswith('/roles.sqlite'));topic_ref=next(r for r in tm['outputs']if r['path'].endswith('/topics.sqlite'));refs.extend([role_ref,topic_ref]);view=View(root,m,base)
    view.db.execute('ATTACH DATABASE ? AS roles',(verify(root,role_ref).as_uri()+'?mode=ro',));view.db.execute('ATTACH DATABASE ? AS topics',(verify(root,topic_ref).as_uri()+'?mode=ro',))
    cohorts={};dbs={};raw={};parsed_cache={};parent_cache={};counts=Counter();reasons=Counter();checked_hash=hashlib.sha256();flagged=dest/'flagged.jsonl';checked=dest/'checked.jsonl';db=sqlite3.connect(dest/'flags.sqlite');db.execute('CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey TEXT NOT NULL,row_sha TEXT NOT NULL,decision_sha TEXT NOT NULL)')
    def database(ref):
        if ref['path']not in dbs:
            p=verify(root,ref);refs.append(binding(root,p));dbs[ref['path']]=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
        return dbs[ref['path']]
    for cohort in m['inputs']:
        leaf_path=verify(root,dict(path=cohort['consumption_path'],sha256=cohort['consumption_sha256']));leaf=json.loads(leaf_path.read_text())
        if leaf.get('release_protocol','').startswith('wiki-selected-prose-release-'):
            pm_path=verify(root,leaf['input_manifest']);pm=json.loads(pm_path.read_text());refs.extend([binding(root,leaf_path),binding(root,pm_path)]);cohorts[cohort['run_id']]=dict(path=pm['database_path'],sha256=pm['database_sha256'])
    try:
        with flagged.open('x',encoding='utf-8')as out,checked.open('xb')as allrows:
            query='''SELECT s.cid,s.pkey,s.row_sha,s.cohort,t.blocked FROM selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE r.r1_candidate=1 ORDER BY s.ordinal'''
            for cid,pkey,row_sha,cohort,title_blocked in view.db.execute(query):
                row=view.get(cid);is_wiki=cohort in cohorts;findings=policy.findings(row['text'],is_wiki);counts['scanned_chunks']+=1;counts['wiki_chunks_scanned']+=is_wiki
                entry=json.dumps([cid,row_sha,bool(findings)],separators=(',',':')).encode()+b'\n';allrows.write(entry);checked_hash.update(entry)
                if findings:
                    md=row['context_metadata_provenance'];ref=md['parent_reference'];key=(ref['path'],md['parent_record_id'])
                    if key not in parent_cache:
                        parent=unpack(database(ref).execute('SELECT payload FROM records WHERE rid=?',(key[1],)).fetchone()[0])
                        if digest(parent)!=md['parent_payload_sha256']:raise ValueError('flagged parent payload differs')
                        parent_cache[key]=parent
                    parent=parent_cache[key];a,b=row['char_start'],row['char_end'];loc=parent['upstream_locator'];body=parent['content']['text']
                    if body[a:b]!=row['text']or text_hash(body)!=row['doc_version']:raise ValueError('flagged source span differs')
                    source_proof={}
                    if is_wiki:
                        if key not in parsed_cache:
                            parsed_row=unpack(database(cohorts[cohort]).execute('SELECT payload FROM records WHERE id=?',(parent['record_id'],)).fetchone()[0]);deriv=parent['metadata']['wiki_derivation'];original_db=database(deriv['original_parent_ref']);original=final_record(SimpleNamespace(db=original_db),unpack(original_db.execute('SELECT payload FROM records WHERE rid=?',(deriv['original_parent_record_id'],)).fetchone()[0]));source=original['content']['text']
                            if original['row_sha256']!=deriv['original_row_sha256']or text_hash(source)!=deriv['original_wikitext_sha256']or parsed_row['source_text']!=source or parsed_row['parsed']['text']!=body or original['source_hash']!=parent['source_hash'] or parsed_row['parent_record_id']!=original['record_id']or parsed_row['original_source_ref']!=deriv['original_parent_ref']:raise ValueError('Wiki archived derivation differs')
                            replay=wiki_plaintext.parse(source)
                            if replay!=parsed_row['parsed']:raise ValueError('Wiki parser replay differs')
                            parsed_cache[key]=(replay,source,deriv)
                        parsed,source,deriv=parsed_cache[key];source_proof=dict(basis='archived_wikitext_and_parser_replayed_not_raw_bz2_page_replay',original_parent_reference=deriv['original_parent_ref'],original_parent_record_id=deriv['original_parent_record_id'],original_wikitext_sha256=text_hash(source))
                        for finding in findings:
                            if finding['reason']=='suspect_source_numeric_transcription':
                                x,y=finding['chunk_span'];finding.update(parent_span=[a+x,a+y],**source_numeric_map(parsed,source,a+x,a+y,finding['surface']))
                    elif loc['type']=='jats_xml':
                        if loc['path']not in raw:
                            p=verify(root,dict(path=loc['path'],sha256=parent['source_hash']));refs.append(binding(root,p));raw[loc['path']]=jats.content(jats.read(p))
                        content,metadata,_,original=raw[loc['path']]
                        if content!=parent['content']or metadata['source_positions']!=parent['metadata']['source_positions']or text_hash(original)!=parent['original_text_hash']:raise ValueError('JATS source replay differs')
                        source_proof=dict(basis='raw_jats_xml_replayed',source_nodes=[p for p in metadata['source_positions']if p['char_start']<b and p['char_end']>a])
                    else:raise ValueError('flagged source requires an explicit source replayer')
                    result=dict(chunk_id=cid,parent_key=pkey,row_sha256=row_sha,text_sha256=text_hash(row['text']),parent_span=[a,b],source_locator=loc,source_hash=row['source_hash'],doc_version=row['doc_version'],source_family=row['source_family'],split=row['split'],parent_reference=ref,parent_record_id=parent['record_id'],parent_payload_sha256=md['parent_payload_sha256'],findings=findings,source_proof=source_proof,title_already_blocked=bool(title_blocked),provisional_default_query_block=True,numeric_repair_performed=False,formal_R1=False,expert_review_status='none')
                    out.write(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n');db.execute('INSERT INTO flags VALUES(?,?,?,?)',(cid,pkey,row_sha,digest(result)));counts['flagged_chunks']+=1;counts['flagged_already_title_blocked']+=bool(title_blocked);reasons.update({f['reason']for f in findings})
                if counts['scanned_chunks']%50000==0:db.commit();print('integrity scanned',counts['scanned_chunks'],'flagged',counts['flagged_chunks'],flush=True)
        db.commit()
        expected=view.db.execute('SELECT count(*) FROM selected s JOIN roles.roles r ON r.pkey=s.pkey WHERE r.r1_candidate=1').fetchone()[0]
        if counts['scanned_chunks']!=expected:raise ValueError('integrity scan incomplete')
        title_n=view.db.execute('SELECT count(*) FROM selected s JOIN roles.roles r ON r.pkey=s.pkey JOIN topics.topics t ON t.pkey=s.pkey WHERE r.r1_candidate=1 AND t.blocked=0').fetchone()[0]
    finally:
        view.close();db.close()
        for handle in dbs.values():handle.close()
    runtime_path=root/'configs/acquisition/global-expansion-20261024/wiki-structured-parse-20261028.json';runtime=json.loads(runtime_path.read_text());refs.append(binding(root,runtime_path))
    import mwparserfromhell as mw
    if not Path(mw.__file__).resolve().is_relative_to(root/runtime['parser_runtime']):raise ValueError('unexpected Wiki parser runtime')
    for ref in runtime['parser_artifacts']:refs.append(binding(root,verify(root,ref)))
    for ref in refs:verify_binding(root,ref)
    if any(pointers[k].read_bytes()!=saved[k]for k in pointers):raise ValueError('active source changed during integrity scan')
    removed=counts['flagged_chunks']-counts['flagged_already_title_blocked'];report=dict(schema_version=VERSION,status='complete',active_snapshot=m['output_id'],counts=dict(counts),by_reason=dict(reasons),flagged_parents=len(parent_cache),wiki_parents_replayed=len(parsed_cache),jats_raw_files_replayed=len(raw),checked_membership_sha256=checked_hash.hexdigest(),title_scope_candidates=title_n,additional_default_exclusions=removed,remaining_candidate_chunks=title_n-removed,formal_R1=0,expert_precision=None,expert_recall=None,limitation='All original-role chunks checked for exact publication/link fullmatches; only Wiki chunks checked for two literal numeric surfaces. Source replay for flagged parents only. Unflagged is not quality passed; no inferred replacement numbers, semantic relevance or new rights.')
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,active_snapshot=m['output_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],role_manifest=rptr['manifest'],topic_manifest=tptr['manifest'],inputs=refs,outputs=[binding(root,p)for p in (dest/'flags.sqlite',flagged,checked,dest/'report.json')]))
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True);p.add_argument('--policy',default='configs/data-quality/source-integrity-v1.json');a=p.parse_args();run(a.root,a.run_id,a.policy)
