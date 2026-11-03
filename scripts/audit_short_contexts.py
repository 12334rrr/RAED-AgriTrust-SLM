"""Recheck frozen short flags on current unchanged rows, with source roles."""
import argparse,json,re,sqlite3,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.selection_view import View,unpack,verify
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.data_pipeline import jats
from raed_agritrust.short_context import disposition,VERSION
import raed_agritrust.short_context as short_module


def run(root,run_id,role_manifest):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid short review ID')
    out=root/'data/processed/short-context-review'/run_id;out.mkdir(parents=True,exist_ok=False)
    bm=root/'data/processed/data-completion/data-completion-20261103-02/manifest.json';old=json.loads(bm.read_text())
    qref=next(r for r in old['outputs'] if r['path'].endswith('/qualification.sqlite'))
    old_selection=next(r for r in old['inputs'] if r['path'].endswith('/selection.sqlite'))
    scanner=next(r for r in old['inputs'] if r['path'].endswith('/data_completion.py'))
    pointer=root/'data/manifests/active-consolidated-index.json';ptr=json.loads(pointer.read_text());mp=verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256']));m=json.loads(mp.read_text());base=root/'data/processed/acquisition-release'/ptr['run_id']
    rm=json.loads(role_manifest.read_text());role_ref=next(r for r in rm['outputs'] if r['path'].endswith('/roles.sqlite'))
    if rm['source_snapshot']!=ptr['run_id'] or rm['selection_sha256']!=m['selection_sha256']:raise ValueError('role snapshot differs')
    refs=[binding(root,p) for p in (bm,mp,pointer,role_manifest,base/'selection.sqlite',Path(__file__),Path(short_module.__file__),Path(jats.__file__))]+[qref,old_selection,scanner,role_ref]
    for ref in refs:verify_binding(root,ref)
    view=View(root,m,base);db=sqlite3.connect(':memory:')
    for name,ref in [('current',binding(root,base/'selection.sqlite')),('prior',old_selection),('quality',qref),('rolemap',role_ref)]:
        db.execute('ATTACH DATABASE ? AS '+name,((root/ref['path']).as_uri()+'?mode=ro',))
    if db.execute('SELECT count(*) FROM current.selected c LEFT JOIN prior.selected p ON p.cid=c.cid WHERE p.cid IS NULL OR p.row_sha!=c.row_sha').fetchone()[0]:raise ValueError('current rows are not an unchanged baseline subset')
    if db.execute('SELECT count(*) FROM current.selected c LEFT JOIN quality.qualification q ON q.cid=c.cid WHERE q.cid IS NULL').fetchone()[0]:raise ValueError('prior screening lacks current rows')
    counts=Counter();by_role=Counter();decisions=Counter();parents={};connections={};raw={}
    target=out/'short-review.jsonl';review=out/'nonqa-context-review.jsonl'
    try:
        with target.open('x',encoding='utf-8')as dest,review.open('x',encoding='utf-8')as nonqa:
            query='''SELECT s.cid,s.pkey,r.role,q.text_sha FROM current.selected s JOIN quality.qualification q ON q.cid=s.cid JOIN rolemap.roles r ON r.pkey=s.pkey WHERE q.reason LIKE '%"short_context_review"%' ORDER BY s.pkey,s.ordinal'''
            for cid,pkey,role,sha in db.execute(query):
                chunk=view.get(cid);md=chunk['context_metadata_provenance'];ref=md['parent_reference']
                if text_hash(chunk['text'])!=sha or len(chunk['text'].strip())>=80:raise ValueError('frozen short flag/text differs')
                if role=='ordinary_qa':
                    # Full-parent role audit already binds the parent's payload.
                    # No adjacent QA row is consulted or joined.
                    full_md=unpack(view.db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()[0])
                    a,b=chunk['char_start'],chunk['char_end'];row=dict(chunk_id=cid,parent_span=[a,b],trimmed_chars=len(chunk['text'].strip()),whole_available_parent=a==0 and b==full_md['parent_chars'],role=role,disposition='ordinary_qa_not_original_knowledge',formal_R1=False,automatic_merge_performed=False)
                else:
                    key=(ref['path'],md['parent_record_id'])
                    if key not in parents:
                        if ref['path'] not in connections:
                            path=verify(root,ref);refs.append(binding(root,path));connections[ref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                        parent=unpack(connections[ref['path']].execute('SELECT payload FROM records WHERE rid=?',(key[1],)).fetchone()[0]);parents[key]=parent
                        if digest(parent)!=md['parent_payload_sha256']:raise ValueError('short parent changed')
                        loc=parent['upstream_locator']
                        if loc['type']=='jats_xml':
                            if loc['path'] not in raw:
                                path=verify(root,dict(path=loc['path'],sha256=parent['source_hash']));refs.append(binding(root,path));raw[loc['path']]=jats.content(jats.read(path))
                            content,metadata,_,original=raw[loc['path']]
                            if content!=parent['content'] or metadata['source_positions']!=parent['metadata']['source_positions'] or text_hash(original)!=parent['original_text_hash']:raise ValueError('short JATS raw replay differs')
                    parent=parents[key];row=disposition(chunk,parent,role);counts['jats_raw_replayed_chunks']+=parent['upstream_locator']['type']=='jats_xml'
                    a,b=chunk['char_start'],chunk['char_end']
                    row.update(text=chunk['text'],title_path=chunk.get('title_path',[]),source_locator=parent['upstream_locator'],parent_reference=ref,parent_record_id=parent['record_id'],context_before=parent['content']['text'][max(0,a-160):a],context_after=parent['content']['text'][b:b+160],context_is_answer_support=False)
                    nonqa.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
                    counts['suspect_numeric_surface']+=row['suspect_numeric_surface']
                counts['rows']+=1;counts['whole_available_parent']+=row['whole_available_parent'];by_role[role]+=1;decisions[row['disposition']]+=1
                row.update(text_sha256=sha,source_family=chunk['source_family'],split=chunk['split'],doc_version=chunk['doc_version'])
                dest.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    finally:
        view.close();db.close()
        for connection in connections.values():connection.close()
    for ref in refs:verify_binding(root,ref)
    report=dict(schema_version=VERSION,status='complete',active_snapshot=ptr['run_id'],corpus_sha256=m['corpus_sha256'],counts=dict(counts),by_role=dict(by_role),dispositions=dict(decisions),jats_raw_files=len(raw),formal_R1=0,
                scope='Reuses the frozen all-row under-80 scan only after exact current row-signature subset comparison; rechecks every flagged text. No new scan of unflagged lengths. QA is not merged; sentence shape/context snippets are not expert semantic or numerical validation.')
    dump(out/'report.json',report);dump(out/'manifest.json',dict(inputs=refs,outputs=[binding(root,target),binding(root,review),binding(root,out/'report.json')]))
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True);p.add_argument('--role-manifest',required=True,type=Path);a=p.parse_args();run(Path(a.root),a.run_id,a.role_manifest.resolve())
