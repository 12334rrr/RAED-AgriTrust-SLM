"""Wait for and recover the historical pesticide worker without duplicate calls."""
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
from raed_agritrust.codex_recovery import archive_failed_attempts,recovery_delay
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import dump

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True)
p.add_argument('--model',default='gpt-6.1-sol');a=p.parse_args()
if not a.run_id.replace('-','').isalnum()or len(a.run_id)>90:p.error('invalid run ID')
source=ROOT/'data/processed/codex-pesticide-preparation'/a.run_id
work=ROOT/'data/interim'/(a.run_id+'-supervisor');work.mkdir(parents=True,exist_ok=True)


def status(state,**kwargs):
    dump(work/'_status.json',dict(status=state,pid=os.getpid(),at=datetime.now(timezone.utc).isoformat(),**kwargs))


attempt=0
with lease(work/'_controller.lock'):
 while True:
  if live_lease(source/'worker.lock')is True:
   status('watching_live_worker');time.sleep(30);continue
  saved=json.loads((source/'status.json').read_text())if(source/'status.json').exists()else{}
  if saved.get('status')=='source_queue_processed':status('worker_terminal',worker=saved);break
  failure=json.loads((source/'recovery-status.json').read_text())if(source/'recovery-status.json').exists()else{}
  if failure:
   reason=failure['reason']
   if not any(s in reason for s in ('Codex CLI failed','Codex request timed out','prior uncertain call')):
    status('validation_failure_requires_diagnosis',worker=failure);break
   attempt+=1
   delay=recovery_delay(reason,failure['at'],datetime.now(timezone.utc),attempt)
   moved=archive_failed_attempts(source/'receipts')
   status('backoff_before_logged_retry',seconds=delay,archived_files=len(moved),worker=failure)
   for elapsed in range(0,delay,30):time.sleep(min(30,delay-elapsed))
  with(work/f'_worker-{attempt:04d}.log').open('a')as log:
   child=subprocess.Popen([sys.executable,'-u',str(ROOT/'scripts/run_codex_pesticide_preparation_v2.py'),
      '--run-id',a.run_id,'--model',a.model],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
   status('worker_started',child_pid=child.pid)
   code=child.wait()
  if code and not(source/'recovery-status.json').exists():status('unexpected_worker_exit',exit_code=code);break
