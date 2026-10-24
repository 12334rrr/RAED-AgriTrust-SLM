"""Watch one frozen public plan and normalize each verified FAOSTAT ZIP fully."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.contract import digest, file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.statistics_assets import build_table


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--plan',required=True,type=Path)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=24)
    ap.add_argument('--encodings',type=Path,help='Explicit archive-hash-bound per-member encoding review')
    ap.add_argument('--retry-failures',action='store_true',help='Retain old errors and retry after a parser repair')
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24]')
    plan=json.loads(args.plan.read_text())
    encoding_review=json.loads(args.encodings.read_text()) if args.encodings else {}
    directory=ROOT/'data/interim'/args.run_id
    output=ROOT/'data/processed/statistics'/args.run_id
    manifest=ROOT/'data/manifests'/args.run_id/'consumption.json'
    deadline=time.time()+3600*args.max_hours
    with lease(directory/'_worker.lock'):
        checkpoint=directory/'_checkpoint.json'
        state=json.loads(checkpoint.read_text()) if checkpoint.exists() else dict(plan_sha256=digest(plan),completed={},failures={})
        if state['plan_sha256']!=digest(plan):raise ValueError('frozen plan changed')
        # Upgrade aggregate labels without changing immutable database bytes.
        for result in state['completed'].values():
            result['observation_rows']=sum(m['rows'] for m in result['members'] if m['headers'].count('Value')==1)
            result['aggregation_revision']='statistical-value-column-v2'
            for member in result['members']:
                member['role']='observations' if member['headers'].count('Value')==1 else 'codebook_or_metadata'
            result['catalog_count_matches']=result['observation_rows']==result['declared_catalog_rows']
        for key,review in encoding_review.items():
            failure=state['failures'].get(key)
            if failure and failure['error_type']=='UnicodeDecodeError':
                state.setdefault('prior_encoding_failures',{})[key]=state['failures'].pop(key)
        if args.retry_failures:
            state.setdefault('prior_failure_rounds',[]).append(state['failures'].copy())
            state['failures']={}
        specs=[o for o in plan['objects'] if o['format']=='zip']
        queue=ROOT/'data/interim'/plan['run_id']/'_queue.sqlite'
        while time.time()<deadline:
            verified={}
            if queue.exists():
                with sqlite3.connect(queue.as_uri()+'?mode=ro',uri=True) as db:
                    verified={r[0]:r[1] for r in db.execute("SELECT id,sha256 FROM object WHERE state='downloaded_verified'")}
            for spec in specs:
                key=spec['object_id']
                if key not in verified or key in state['completed'] or key in state['failures']:continue
                try:
                    path=ROOT/spec['path']
                    if file_hash(path)!=verified[key]:raise ValueError('raw source drift')
                    review=encoding_review.get(key,{})
                    if review and review['source_sha256']!=verified[key]:raise ValueError('encoding review source drift')
                    def progress(p):
                        atomic_json(directory/'_status.json',dict(status='normalizing',dataset=key,pid=os.getpid(),at=now(),**p))
                    result=build_table(path,output/(key+'.sqlite'),expanded_max=plan['expanded_max_bytes'],
                                       reserve_bytes=plan['reserve_bytes'],progress=progress,encodings=review.get('members'))
                    result['source_path']=spec['path']
                    result['database']=str(Path(result['database']).relative_to(ROOT))
                    result['dataset_metadata']=spec['dataset_metadata']
                    result['rights']=spec['rights']
                    result['declared_catalog_rows']=int(spec['dataset_metadata']['FileRows'])
                    result['catalog_count_matches']=result['observation_rows']==result['declared_catalog_rows']
                    if review:result['encoding_review']=review
                    state['completed'][key]=result
                except Exception as exc:
                    state['failures'][key]=dict(error_type=type(exc).__name__,error=str(exc)[:250],at=now())
                atomic_json(checkpoint,state)
                payload=dict(schema_version='statistics-consumption-v1',run_id=args.run_id,at=now(),
                             status='partial_normalized_quarantined',datasets=state['completed'],failures=state['failures'],
                             expected_datasets=len(specs),normalized_datasets=len(state['completed']),
                             total_table_rows=sum(x['rows'] for x in state['completed'].values()),
                             observation_rows=sum(x['observation_rows'] for x in state['completed'].values()),formal_R1=0,
                             catalog_count_mismatch_datasets=sum(not x['catalog_count_matches'] for x in state['completed'].values()),
                             count_notice='All acquired archive records retained; mismatches with advertised catalog row counts remain unresolved and quarantined',
                             formal_R3=0,formal_R4=0,teacher_calls=0)
                atomic_json(manifest,payload)
                print(json.dumps({k:v for k,v in payload.items() if k not in ('datasets','failures')}),flush=True)
            if len(state['completed'])+len(state['failures'])==len(specs):
                payload=json.loads(manifest.read_text())
                payload['status']='selected_archives_processed_quarantined'
                payload['failed_datasets']=len(state['failures'])
                atomic_json(manifest,payload)
                atomic_json(directory/'_status.json',dict(status='all_selected_datasets_processed_with_terminal_exclusions',pid=os.getpid(),at=now()))
                return
            atomic_json(directory/'_status.json',dict(status='waiting_for_verified_raw',pid=os.getpid(),at=now(),completed=len(state['completed'])))
            time.sleep(30)
        atomic_json(directory/'_status.json',dict(status='time_cap_checkpoint',pid=os.getpid(),at=now()))


if __name__=='__main__':main()
