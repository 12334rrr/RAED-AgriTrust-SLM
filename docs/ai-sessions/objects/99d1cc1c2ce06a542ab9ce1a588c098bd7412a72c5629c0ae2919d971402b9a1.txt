"""Review every current original-evidence parent title with frozen literal rules."""
import argparse,json,re,sqlite3,sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.selection_view import View,verify,unpack
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.title_scope import TitlePolicy,VERSION
import raed_agritrust.title_scope as title_module


def run(root,run_id,policy_path):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid title audit ID')
    dest=root/'data/processed/title-scope'/run_id;dest.mkdir(parents=True,exist_ok=False)
    pp=root/'data/manifests/active-consolidated-index.json';pointer=json.loads(pp.read_text());mp=verify(root,dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256']));m=json.loads(mp.read_text());base=root/'data/processed/acquisition-release'/pointer['run_id']
    rp=root/'data/manifests/active-evidence-roles.json';rptr=json.loads(rp.read_text());rmp=verify(root,rptr['manifest']);rm=json.loads(rmp.read_text())
    if rm['source_snapshot']!=pointer['run_id'] or rm['selection_sha256']!=m['selection_sha256'] or rm['corpus_sha256']!=m['corpus_sha256']:raise ValueError('title role snapshot differs')
    role_ref=next(r for r in rm['outputs'] if r['path'].endswith('/roles.sqlite'));role_path=verify(root,role_ref)
    policy=TitlePolicy(json.loads(policy_path.read_text()))
    refs=[binding(root,p) for p in (pp,mp,rp,rmp,policy_path,Path(__file__),Path(title_module.__file__),base/'selection.sqlite')]+[role_ref]
    view=View(root,m,base);view.db.execute('ATTACH DATABASE ? AS rolemap',(role_path.as_uri()+'?mode=ro',));handles={};counts=Counter();statuses=defaultdict(Counter)
    db=sqlite3.connect(dest/'topics.sqlite');db.execute('CREATE TABLE topics(pkey TEXT PRIMARY KEY,status TEXT NOT NULL,blocked INTEGER NOT NULL,parent_sha TEXT NOT NULL,title_sha TEXT NOT NULL,decision_sha TEXT NOT NULL)')
    evidence=dest/'title-review.jsonl';review=dest/'blocked-title-review.jsonl'
    try:
        query='''SELECT m.pkey,m.payload,r.parent_sha,r.record_id,count(s.cid),sum(s.length) FROM metadata m JOIN selected s ON s.pkey=m.pkey JOIN rolemap.roles r ON r.pkey=m.pkey WHERE r.r1_candidate=1 GROUP BY m.pkey'''
        with evidence.open('x',encoding='utf-8') as out,review.open('x',encoding='utf-8') as blocked:
            for pkey,blob,parent_sha,rid,n,length in view.db.execute(query):
                md=unpack(blob);ref=md['parent_reference']
                if ref['path'] not in handles:
                    path=verify(root,ref);refs.append(binding(root,path));handles[ref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                parent=unpack(handles[ref['path']].execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()[0])
                if digest(parent)!=parent_sha or parent_sha!=md['parent_payload_sha256'] or parent['record_id']!=md['parent_record_id']:raise ValueError('title parent payload differs')
                result=policy.review(parent)
                result.update(parent_key=pkey,parent_record_id=rid,parent_payload_sha256=parent_sha,title=parent['content'].get('title') or '',source_hash=parent['source_hash'],source_locator=parent['upstream_locator'],parent_reference=ref,selected_chunks=n)
                db.execute('INSERT INTO topics VALUES(?,?,?,?,?,?)',(pkey,result['status'],int(result['provisional_default_query_block']),parent_sha,result['title_sha256'],digest(result)))
                out.write(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n')
                if result['provisional_default_query_block']:blocked.write(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n')
                counts['parents']+=1;counts['chunks']+=n;statuses[result['status']].update(parents=1,chunks=n,token_length=length)
                if counts['parents']%10000==0:db.commit();print('title parents',counts['parents'],'chunks',counts['chunks'],flush=True)
        db.commit()
        expected=view.db.execute('SELECT count(DISTINCT s.pkey),count(*) FROM selected s JOIN rolemap.roles r ON r.pkey=s.pkey WHERE r.r1_candidate=1').fetchone()
        if expected!=(counts['parents'],counts['chunks']):raise ValueError('title scope coverage incomplete')
    finally:
        db.close();view.close()
        for handle in handles.values():handle.close()
    for ref in refs:verify_binding(root,ref)
    blocked_count=sum(v['chunks'] for k,v in statuses.items() if k in ('clinical_food_title_review','clinical_title_review','industrial_title_review'))
    report=dict(schema_version=VERSION,status='complete',run_id=run_id,active_snapshot=pointer['run_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],role_manifest=rptr['manifest'],policy_sha256=policy.sha,
                counts=dict(counts),by_status={k:dict(v) for k,v in statuses.items()},provisionally_blocked_chunks=blocked_count,remaining_title_scope_candidates=counts['chunks']-blocked_count,
                minimum_source_gap_under_provisional_scope=max(0,1000000-counts['chunks']+blocked_count),formal_R1=0,expert_precision=None,expert_recall=None,
                limitation='Every original-role parent title checked, not every child semantic topic. Literal title signals; reversibly blocked whole parents can contain useful background. No source license or expert/factual acceptance added.')
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,active_snapshot=pointer['run_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],role_manifest=rptr['manifest'],inputs=refs,outputs=[binding(root,dest/'topics.sqlite'),binding(root,evidence),binding(root,review),binding(root,dest/'report.json')]))
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True);p.add_argument('--policy',type=Path,default=Path('configs/data-quality/title-scope-v2.json'));a=p.parse_args();run(Path(a.root),a.run_id,a.policy.resolve())
