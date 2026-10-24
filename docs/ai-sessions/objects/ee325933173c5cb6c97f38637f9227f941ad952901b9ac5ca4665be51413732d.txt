"""Hash-bound, keyless/free OpenAlex metadata lookup; article rights stay separate.

Lookup has an explicit request cap, serial 1 request/second and persistent
Retry-After. No registration, credentials, mailto identity or billed key is used.
Fulltext uses the common reviewed public asset queue, never an OA flag alone.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import Queue,retry_after,lease,UA
from raed_agritrust.dashboard.registration import register_batch
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def load_worklist(path,expected):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        raise ValueError('DOI input SHA256 mismatch')
    if path.suffix=='.parquet':
        import pyarrow.parquet as pq
        pf=pq.ParquetFile(path)
        if 'doi' not in pf.schema_arrow.names:
            raise ValueError('worklist missing explicit doi column')
        values=(r['doi'] for b in pf.iter_batches(columns=['doi'],batch_size=4096) for r in b.to_pylist())
    else:
        values=path.read_text(encoding='utf-8').splitlines()
    dois=[]
    for v in values:
        if not isinstance(v,str):raise ValueError('nonstring DOI')
        v=re.sub(r'^https?://(?:dx\.)?doi.org/','',v.strip(),flags=re.I).lower()
        if not re.fullmatch(r'10\.\d{4,9}/\S+',v):raise ValueError('malformed DOI in worklist')
        dois.append(v)
    if not dois:raise ValueError('empty DOI worklist')
    return sorted(set(dois))


def lookup(args):
    dois=load_worklist(args.worklist,args.worklist_sha256)
    if args.dry_run:
        return dict(mode='dry-run',network_requests=0,input_dois=len(dois),batches=(len(dois)+99)//100,max_requests=args.max_requests)
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',args.run_id):raise ValueError('unsafe run ID')
    directory=ROOT/'data/interim'/args.run_id
    statepath=directory/'_lookup.json'
    with lease(directory/'_lookup.lock'):
        state=json.loads(statepath.read_text()) if statepath.exists() else dict(
            input_sha256=args.worklist_sha256,requests=0,completed=[],next_retry_at=0,spend=0,mode='keyless_free')
        if state['input_sha256']!=args.worklist_sha256:raise ValueError('input changed; use a fresh run ID')
        if state['next_retry_at']>time.time():return state
        for start in range(0,len(dois),100):
            batch=dois[start:start+100]
            key=hashlib.sha256(json.dumps(batch).encode()).hexdigest()
            if key in state['completed']:continue
            if state['requests']>=args.max_requests:
                state['status']='blocked_by_request_budget';break
            url='https://api.openalex.org/works?'+urllib.parse.urlencode({
                'filter':'doi:'+'|'.join(batch),'per_page':100,
                'select':'id,doi,title,open_access,best_oa_location,primary_location,publication_year,type'})
            state['requests']+=1
            atomic_json(statepath,state)
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=40) as r:
                    body=r.read(16*2**20+1)
                    if len(body)>16*2**20:raise ValueError('response byte budget exceeded')
                    payload=json.loads(body)
                    if not isinstance(payload.get('results'),list):raise ValueError('unknown API schema')
                    actual={k:r.headers.get(k) for k in ['X-RateLimit-Limit','X-RateLimit-Remaining','X-RateLimit-Credits-Used','X-RateLimit-Reset']}
                raw=ROOT/f'data/raw/external/openalex/{args.run_id}/{key}.json'
                raw.parent.mkdir(parents=True,exist_ok=True)
                if raw.exists() and raw.read_bytes()!=body:raise ValueError('raw immutable response already differs')
                part=raw.with_suffix('.json.part');part.write_bytes(body);part.replace(raw)
                register_batch(ROOT,[dict(path=raw.relative_to(ROOT).as_posix(),adapter='file_asset',
                    dataset='OpenAlex题录定位[非全文许可]',source_id='openalex-keyless-metadata',parsed_records=None)])
                state['completed'].append(key)
                state['last_response']=dict(meta=payload.get('meta'),limits=actual,at=now(),results=len(payload['results']))
            except urllib.error.HTTPError as exc:
                state['last_http']=exc.code
                state['status']='rate_limited' if exc.code==429 else 'blocked_by_access'
                if exc.code in (429,503):state['next_retry_at']=retry_after(exc.headers.get('Retry-After'))
                atomic_json(statepath,state);return state
            except (OSError,ValueError) as exc:
                state.update(status='failed',error_type=type(exc).__name__)
                atomic_json(statepath,state);return state
            atomic_json(statepath,state)
            print(json.dumps({'completed_batches':len(state['completed']),'requests':state['requests']}),flush=True)
            time.sleep(1)
        else:state['status']='selected_worklist_complete'
        atomic_json(statepath,state)
        return state


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command',choices=['lookup','download'])
    ap.add_argument('--worklist',type=Path)
    ap.add_argument('--worklist-sha256')
    ap.add_argument('--run-id',default='global-openalex-20261024-01')
    ap.add_argument('--max-requests',type=int,default=100)
    ap.add_argument('--asset-plan',type=Path)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args()
    if args.max_requests<1:ap.error('--max-requests must be positive')
    if args.command=='download':
        if not args.asset_plan:ap.error('download requires reviewed --asset-plan; OA locator is not permission')
        queue=Queue(ROOT,json.loads(args.asset_plan.read_text()))
        result=queue.dry_run() if args.dry_run else queue.run()
        result={k:v for k,v in result.items() if k!='objects'}
    else:
        if not args.worklist or not args.worklist_sha256:ap.error('lookup requires --worklist and --worklist-sha256')
        result=lookup(args)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0

if __name__=='__main__':raise SystemExit(main())
