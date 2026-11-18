"""Idempotently start existing data queues in detached local sessions."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import dump

# Existing run IDs intentionally resume their frozen inputs and successful calls.
JOBS=[
 ('knowledge','data/processed/codex-knowledge-review/codex-knowledge-20261118-01/worker.lock',
  'data/processed/codex-knowledge-review/codex-knowledge-20261118-01/status.json','source_queue_processed',
  ['scripts/run_codex_knowledge_review.py','--run-id','codex-knowledge-20261118-01']),
 ('pmc','data/interim/pmc-data-continuation-20261117-01/_controller.lock',
  'data/interim/pmc-data-continuation-20261117-01/_status.json','frozen_remaining_discovery_processed',
  ['scripts/continue_pmc_data.py','--search','data/interim/data-continuation-20261117-01/_pmc-remaining.json','--run-id','pmc-data-continuation-20261117-01','--versions','data/interim/global-pmc-inventory-selection-20261024-01/_selected-versions.json']),
 ('license','data/interim/pmc-data-license-20261117-01/_worker.lock',None,None,
  ['scripts/consume_pmc_continuation.py','--acquisition-run','pmc-data-continuation-20261117-01','--run-id','pmc-data-license-20261117-01']),
 ('screen','data/interim/pmc-data-screen-20261117-01/_worker.lock',None,None,
  ['scripts/screen_pmc_continuation.py','--acquisition-run','pmc-data-continuation-20261117-01','--license-run','pmc-data-license-20261117-01','--run-id','pmc-data-screen-20261117-01']),
 ('codex','data/interim/codex-preparation-20261117-01-supervisor/_controller.lock',
  'data/processed/codex-preparation/codex-preparation-20261117-01/status.json',('candidate_target_reached','source_exhausted'),
  ['scripts/supervise_codex_preparation.py','--run-id','codex-preparation-20261117-01','--target','20000','--worker-script','run_codex_data_preparation_v2.py','--model','gpt-6.1-sol']),
 ('pesticide','data/interim/codex-pesticide-20261117-01-supervisor/_controller.lock',
  'data/processed/codex-pesticide-preparation/codex-pesticide-20261117-01/status.json','source_queue_processed',
  ['scripts/supervise_codex_pesticide.py','--run-id','codex-pesticide-20261117-01']),
 ('repair','data/processed/codex-pesticide-quote-repair/codex-pesticide-quotes-20261117-01/worker.lock',
  'data/processed/codex-pesticide-quote-repair/codex-pesticide-quotes-20261117-01/status.json','source_queue_processed',
  ['scripts/repair_codex_pesticide_quotes.py','--run-id','codex-pesticide-quotes-20261117-01','--source-run','codex-pesticide-20261117-01']),
 ('retrieval','data/processed/codex-retrieval-review/codex-retrieval-20261117-01/worker.lock',
  'data/processed/codex-retrieval-review/codex-retrieval-20261117-01/status.json','source_queue_processed',
  ['scripts/run_codex_retrieval_review.py','--run-id','codex-retrieval-20261117-01']),
 ('publisher','data/interim/codex-data-publication-20261117-01/_controller.lock',
  'data/interim/codex-data-publication-20261117-01/_status.json','finished',
  ['scripts/publish_continuing_data.py','--run-id','codex-data-publication-20261117-01'])]


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--start',action='store_true');a=p.parse_args()
 work=ROOT/'data/interim/data-continuation-20261117-01';work.mkdir(parents=True,exist_ok=True)
 results=[]
 with lease(work/'_launcher.lock'):
  for name,lock,state_path,terminal,command in JOBS:
   state=json.loads((ROOT/state_path).read_text())if state_path and(ROOT/state_path).exists()else{}
   finished=state.get('status')in (terminal if isinstance(terminal,tuple)else(terminal,))if terminal else False
   live=live_lease(ROOT/lock)is True
   row=dict(name=name,live_lease=live,terminal=finished,status=state.get('status'))
   if a.start and not live and not finished:
    with(work/f'_detached-{name}.log').open('a')as log:
     child=subprocess.Popen([sys.executable,'-u',*command],cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},
       stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    row['started_pid']=child.pid
    for _ in range(50):
     if live_lease(ROOT/lock)is True or child.poll()is not None:break
     time.sleep(.1)
    row['live_lease']=live_lease(ROOT/lock)is True
    row['early_exit']=child.poll()
   results.append(row)
  if a.start:dump(work/'_detached-launch-report.json',results)
 print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
