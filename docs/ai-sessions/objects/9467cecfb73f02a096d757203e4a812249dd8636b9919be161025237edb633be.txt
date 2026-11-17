"""Continue the frozen unattempted PMC discovery through the existing acquisition entry."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.data_completion import binding,verify_binding

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--search',type=Path,required=True)
p.add_argument('--run-id',required=True)
p.add_argument('--versions',type=Path,required=True)
a=p.parse_args()
if not a.run_id.replace('-','').isalnum() or len(a.run_id)>55:p.error('invalid run ID')
base=ROOT/'data/interim'/a.run_id;base.mkdir(exist_ok=True)
refs=[binding(ROOT,a.search),binding(ROOT,a.versions),binding(ROOT,Path(__file__))]
ids=json.loads(a.search.read_text())['esearchresult']['idlist']
with lease(base/'_controller.lock'):
 completed=[]
 for wave,start in enumerate(range(0,len(ids),1000),1):
  for ref in refs:verify_binding(ROOT,ref)
  run=a.run_id+f'-w{wave:03d}'
  exit_path=ROOT/'data/interim'/run/'_exit.json'
  if exit_path.exists():
   if json.loads(exit_path.read_text())['exit_code']!=0:raise RuntimeError('prior wave failed; inspect before resume')
   completed.append(run);continue
  search=base/f'_search-{wave:03d}.json'
  if not search.exists():atomic_json(search,dict(esearchresult=dict(count=str(len(ids)),idlist=ids[start:start+1000])))
  command=[sys.executable,str(ROOT/'scripts/acquire_pmc.py'),'--root',str(ROOT),'--search',str(search),
           '--run-id',run,'--config-dir',str(base/f'_configs-{wave:03d}'),'--versions',str(a.versions)]
  with (base/f'_wave-{wave:03d}.log').open('a') as log:
   process=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
   atomic_json(base/'_status.json',dict(status='running',at=now(),wave=wave,child_pid=process.pid,
       completed=completed,total_ids=len(ids),attempted_before_wave=start,inputs=refs))
   code=process.wait()
  if code:
   atomic_json(base/'_status.json',dict(status='wave_failed',at=now(),wave=wave,exit_code=code,completed=completed))
   raise SystemExit(code)
  completed.append(run)
 atomic_json(base/'_status.json',dict(status='frozen_remaining_discovery_processed',at=now(),completed=completed,inputs=refs))
