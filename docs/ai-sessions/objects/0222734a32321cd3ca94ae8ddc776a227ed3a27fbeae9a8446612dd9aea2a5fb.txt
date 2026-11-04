"""Exercise real masked retrieval and parent contexts, without granting R1."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.source_integrity import active_integrity_view
from raed_agritrust.source_math import apply_mask
from raed_agritrust.selection_view import json_rows
from raed_agritrust.data_completion import binding

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',required=True);a=p.parse_args()
root=Path(a.root).resolve();path=Path(a.manifest).resolve();view=None
try:
    view=active_integrity_view(root);original_n=view.n;original_length=view.total_length
    apply_mask(view,binding(root,path));n=view.db.execute('SELECT count(*) FROM mathdb.flags').fetchone()[0]
    removed_length=view.db.execute('SELECT coalesce(sum(s.length),0) FROM pre_math_selected s JOIN mathdb.flags f ON f.cid=s.cid').fetchone()[0]
    if view.n+n!=original_n or view.total_length+removed_length!=original_length:raise ValueError('masked population/length does not reconcile')
    if view.db.execute('SELECT count(*) FROM selected s JOIN mathdb.flags f ON f.cid=s.cid').fetchone()[0]:raise ValueError('masked member escaped')
    denied=0
    for cid, in view.db.execute('SELECT cid FROM mathdb.flags ORDER BY cid LIMIT 12'):
        for method in (view.get,view.context):
            try:method(cid)
            except ValueError:denied+=1
            else:raise ValueError('flagged member readable through default view')
    queries={}
    for q in ('wheat','soil','玉米'):
        rows=view.search(q,5);queries[q]=[r['chunk_id'] for r in rows]
        if any(view.db.execute('SELECT 1 FROM mathdb.flags WHERE cid=?',(r['chunk_id'],)).fetchone() for r in rows):raise ValueError('flagged search result')
    samples=dict(view.db.execute('SELECT pkey,min(cid) FROM selected WHERE pkey IN (SELECT pkey FROM mathdb.flags) GROUP BY pkey ORDER BY pkey LIMIT 12'))
    findings={key:[] for key in samples}
    for row in json_rows(path.parent/'flagged.jsonl'):
        if row['pkey'] in findings:findings[row['pkey']].extend(row['findings'])
    contexts=0
    for pkey,cid in samples.items():
        context=view.context(cid)
        for segment in context['segments']:
            for f in findings[pkey]:
                if f['exposure']=='source_title_attribution' or (f['position']['char_start']<segment['end'] and f['position']['char_end']>segment['start']):raise ValueError('risk paragraph exposed in sibling context')
        contexts+=1
    print(json.dumps(dict(status='passed',historical_candidates=original_n,math_masked=n,current_candidates=view.n,
        historical_length=original_length,removed_length=removed_length,current_length=view.total_length,
        actual_denied_get_and_context=denied,actual_queries=queries,actual_sibling_contexts_checked=contexts,
        formal_R1=0,independent_hit_at_5=None,mathematical_semantic_accuracy=None),ensure_ascii=False,indent=2))
except (OSError,ValueError,KeyError,StopIteration) as e:p.exit(1,str(e)+'\n')
finally:
    if view is not None:view.close()
