"""Publish verified immutable milestones while the source/model workers run."""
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
from raed_agritrust.data_completion import dump


def read(path):return json.loads(path.read_text())if path.exists()else{}


def publish(script,base,prefix):
    sequence=1
    while(base/f'{prefix}-s{sequence:03d}').exists():sequence+=1
    snapshot=f'{prefix}-s{sequence:03d}'
    command=[sys.executable,str(ROOT/'scripts'/script),'--snapshot',snapshot]
    if 'pesticide'not in script:command+=['--run-id','codex-preparation-20261117-01']
    result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if result.returncode:raise RuntimeError(result.stdout[-2000:])
    return snapshot


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);a=p.parse_args()
 if not a.run_id.replace('-','').isalnum()or len(a.run_id)>90:p.error('invalid run ID')
 work=ROOT/'data/interim'/a.run_id;work.mkdir(parents=True,exist_ok=True)
 mainbase=ROOT/'data/processed/codex-preparation-snapshots'
 pestbase=ROOT/'data/eval/codex-pesticide-snapshots'
 lastmain=max((read(d/'verification.json').get('loaded',0)for d in mainbase.glob('codex-preparation-20261117-01-s*')),default=0)
 lastpest=max((read(d/'report.json').get('source_processed',0)+read(d/'report.json').get('repair_processed',0)
               for d in pestbase.glob('codex-pesticide-20261117-01-s*')),default=0)
 with lease(work/'_controller.lock'):
  while True:
   ms=read(ROOT/'data/processed/codex-preparation/codex-preparation-20261117-01/status.json')
   ps=read(ROOT/'data/processed/codex-pesticide-preparation/codex-pesticide-20261117-01/status.json')
   rs=read(ROOT/'data/processed/codex-pesticide-quote-repair/codex-pesticide-quotes-20261117-01/status.json')
   count=ms.get('counts',{}).get('model_supported_uncalibrated',0)
   pestcount=ps.get('completed',0)+rs.get('completed',0)
   mt=ms.get('status')in ('candidate_target_reached','source_exhausted')
   pt=ps.get('status')==rs.get('status')=='source_queue_processed'
   try:
    if count>=lastmain+500 or(mt and count>lastmain):
     snapshot=publish('publish_codex_preparation_v2.py',mainbase,'codex-preparation-20261117-01')
     lastmain=read(mainbase/snapshot/'verification.json')['loaded']
    if pestcount>=lastpest+48 or(pt and pestcount>lastpest):
     snapshot=publish('publish_codex_pesticide_candidates.py',pestbase,'codex-pesticide-20261117-01')
     report=read(pestbase/snapshot/'report.json');lastpest=report['source_processed']+report['repair_processed']
   except RuntimeError as error:
    dump(work/'_status.json',dict(status='publication_failure_requires_diagnosis',reason=str(error),pid=os.getpid()));raise
   dump(work/'_status.json',dict(status='finished'if mt and pt else'watching_live_workers',pid=os.getpid(),
        latest_published_r3=lastmain,latest_published_pesticide_processed=lastpest))
   if mt and pt:break
   time.sleep(30)


if __name__=='__main__':main()
