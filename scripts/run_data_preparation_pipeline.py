"""Continuously supervise all data workers and preserve the unfinished product DAG."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.preparation_pipeline import PipelineState,worker_state

MAPPING={'knowledge':'r1_semantics','pmc':'source_acquisition','license':'source_permissions','screen':'source_screening',
 'retrieval':'r2_model_review','codex':'r3_generation','pesticide':'r4_pesticide',
 'repair':'r4_pesticide_repair','publisher':'snapshot_publication'}


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True)
 p.add_argument('--once',action='store_true');p.add_argument('--interval',type=int,default=30);a=p.parse_args()
 if not a.run_id.replace('-','').isalnum()or len(a.run_id)>80 or a.interval<10:p.error('invalid arguments')
 out=ROOT/'data/interim'/a.run_id;out.mkdir(parents=True,exist_ok=True)
 refs=[binding(ROOT,Path(__file__)),binding(ROOT,ROOT/'src/raed_agritrust/preparation_pipeline.py'),
       binding(ROOT,ROOT/'scripts/start_data_preparation_workers.py')]
 if(out/'_inputs.json').exists():
  for ref in json.loads((out/'_inputs.json').read_text())['inputs']:verify_binding(ROOT,ref)
 else:dump(out/'_inputs.json',dict(inputs=refs,scope='whole data preparation; no student training; model-assisted labels stay separate from gold'))
 with lease(out/'_controller.lock'):
  state=PipelineState(out/'_pipeline.sqlite')
  try:
   while True:
    result=subprocess.run([sys.executable,str(ROOT/'scripts/start_data_preparation_workers.py'),'--start'],
       cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=120)
    if result.returncode:raise RuntimeError('worker launcher failed; see preserved launch log')
    workers=json.loads(result.stdout)
    for row in workers:
     sid=MAPPING[row['name']]
     state.set(sid,worker_state(row['live_lease'],row['terminal'],row.get('status')),row)
    # Every missing product remains actionable in SQLite and JSON across worker
    # completion and restarts. Nothing waits for an invented human signature.
    snapshot=state.snapshot();dump(out/'_status.json',snapshot)
    dump(out/'_worker-observation.json',dict(workers=workers,observed_at=snapshot['at']))
    if a.once or snapshot['full_data_preparation_complete']:break
    time.sleep(a.interval)
  finally:state.close()


if __name__=='__main__':main()
