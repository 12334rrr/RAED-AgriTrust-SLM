"""Consume every verified page of a frozen CGSpace acquisition plan locally."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.catalog_assets import connect,consume_page,summary,recovery_sources
from raed_agritrust.data_pipeline.contract import digest,file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--run-id',required=True);ap.add_argument('--max-hours',type=float,default=24)
    ap.add_argument('--recovery-plan',type=Path,action='append',default=[])
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24]')
    plan=json.loads(args.plan.read_text());directory=ROOT/'data/interim'/args.run_id
    recoveries=[json.loads(p.read_text()) for p in args.recovery_plan]
    plans=recovery_sources(plan,recoveries)
    recovery_bindings={str(p.resolve().relative_to(ROOT)):file_hash(p) for p in args.recovery_plan}
    path=ROOT/'data/quarantine/cgspace-catalog'/args.run_id/'catalog.sqlite'
    queue=ROOT/'data/interim'/plan['run_id']/'_queue.sqlite';deadline=time.time()+3600*args.max_hours
    with lease(directory/'_worker.lock'):
        previous=ROOT/'data/manifests'/args.run_id/'consumption.json'
        if previous.exists() and json.loads(previous.read_text()).get('database_frozen'):
            raise FileExistsError('completed catalog is immutable')
        bound=directory/'_recovery-binding.json'
        if bound.exists() and not json.loads(bound.read_text()).items()<=recovery_bindings.items():
            raise ValueError('previous recovery provenance cannot be removed or changed')
        atomic_json(bound,recovery_bindings)
        db=connect(path,digest(plan));failures={}
        try:
            while time.time()<deadline:
                existing={r[0] for r in db.execute('SELECT page FROM pages')}
                for source_plan in plans:
                    queue=ROOT/'data/interim'/source_plan['run_id']/'_queue.sqlite'
                    if not queue.exists():continue
                    with sqlite3.connect(queue.resolve().as_uri()+'?mode=ro',uri=True) as source:
                        if source.execute("SELECT value FROM checkpoint WHERE key='plan_sha256'").fetchone()[0]!=digest(source_plan):
                            raise ValueError('catalog queue plan binding differs')
                        verified={r[0]:r[1] for r in source.execute("SELECT id,sha256 FROM object WHERE state='downloaded_verified'")}
                    for spec in source_plan['objects']:
                        number=int(spec['object_id'].split('-')[-1])
                        if spec['object_id'] not in verified or number in existing or str(number) in failures:continue
                        if shutil.disk_usage(ROOT).free<plan['reserve_bytes']:raise OSError('catalog disk reserve boundary')
                        try:
                            consume_page(db,ROOT/spec['path'],spec['path'],verified[spec['object_id']],number)
                            existing.add(number)
                        except (ValueError,KeyError,TypeError) as exc:failures[str(number)]=dict(error_type=type(exc).__name__,error=str(exc)[:200])
                data=summary(db,len(plan['objects']),plan['sources'][0]['initial_total_items'])
                data.update(run_id=args.run_id,at=now(),database=str(path.relative_to(ROOT)),failures=failures,
                            database_frozen=False,pid=os.getpid(),plan_sha256=digest(plan),recovery_plans=recovery_bindings)
                if data['normalized_pages']==len(plan['objects']):
                    db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                    data.update(database_frozen=True,database_sha256=file_hash(path))
                atomic_json(ROOT/'data/manifests'/args.run_id/'consumption.json',data)
                atomic_json(directory/'_status.json',data)
                print(json.dumps({k:v for k,v in data.items() if k not in ('license_distribution','failures')}),flush=True)
                if data['database_frozen']:break
                time.sleep(30)
        finally:db.close()
