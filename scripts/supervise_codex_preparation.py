"""Keep a single Codex preparation worker alive through recoverable transport failures.

Completed receipts remain immutable. Failed attempts are retained under unique
names before an explicitly logged retry. Validation failures need diagnosis.
"""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.codex_recovery import archive_failed_attempts, recovery_delay
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_pipeline.inventory import atomic_json

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--run-id',required=True)
p.add_argument('--target',type=int,default=20000)
p.add_argument('--model',default='gpt-6-astra')
p.add_argument('--batch-size',type=int,default=24)
p.add_argument('--worker-script',choices=('run_codex_data_preparation.py','run_codex_data_preparation_v2.py'),default='run_codex_data_preparation.py')
a=p.parse_args()
if not a.run_id.replace('-','').isalnum() or len(a.run_id)>90:p.error('invalid run ID')
queue=ROOT/'data/processed/codex-preparation'/a.run_id
work=ROOT/'data/interim'/(a.run_id+'-supervisor')
work.mkdir(parents=True,exist_ok=True)
attempt=0

def report(state,**extra):
 atomic_json(work/'_status.json',dict(status=state,pid=os.getpid(),at=datetime.now(timezone.utc).isoformat(),run_id=a.run_id,**extra))

with lease(work/'_controller.lock'):
 while True:
  if live_lease(queue/'worker.lock') is True:
   report('watching_live_worker');time.sleep(30);continue
  status=json.loads((queue/'status.json').read_text())if(queue/'status.json').exists()else{}
  if status.get('status') in ('candidate_target_reached','source_exhausted'):
   report('worker_terminal',worker=status);break
  reason=status.get('reason','')
  if status.get('status')=='needs_recovery':
   if not any(s in reason for s in ('Codex CLI failed','Codex request timed out','prior uncertain call')):
    report('validation_failure_requires_diagnosis',worker=status);break
   attempt+=1
   moved=archive_failed_attempts(queue/'receipts')
   delay=recovery_delay(reason,status['at'],datetime.now(timezone.utc),attempt)
   report('backoff_before_logged_retry',seconds=delay,attempt=attempt,archived_files=len(moved),worker=status)
   for elapsed in range(0,delay,30):time.sleep(min(30,delay-elapsed))
  command=[sys.executable,'-u',str(ROOT/'scripts'/a.worker_script),
           '--run-id',a.run_id,'--target',str(a.target),'--batch-size',str(a.batch_size),'--model',a.model]
  with (work/f'_worker-{attempt:04d}.log').open('a') as log:
   child=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
   report('worker_started',child_pid=child.pid,attempt=attempt)
   code=child.wait()
  if code:
   current=json.loads((queue/'status.json').read_text())if(queue/'status.json').exists()else{}
   if current.get('status')!='needs_recovery':
    report('unexpected_worker_exit',exit_code=code,worker=current);break
