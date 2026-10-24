"""Process all discovered PMC IDs in frozen 1000-object waves, bounded locally.

Waits for the first already-running controller, then acquires and normalizes
later waves. The process is real; no claim of ongoing AI reasoning is made.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import subprocess
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--discovery',type=Path,required=True)
    ap.add_argument('--first-search',type=Path,required=True)
    ap.add_argument('--prior-run',required=True)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=8)
    ap.add_argument('--wave-prefix',default='global-pmc-20261024')
    ap.add_argument('--versions',type=Path)
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be (0,24] hours')
    directory=ROOT/'data/interim'/args.run_id
    deadline=time.time()+args.max_hours*3600
    with lease(directory/'_controller.lock'):
        marker=ROOT/'data/interim'/args.prior_run/'_exit.json'
        while not marker.exists() and time.time()<deadline:
            atomic_json(directory/'_status.json',dict(status='waiting_for_prior_controller',pid=__import__('os').getpid(),at=now(),deadline=deadline))
            time.sleep(30)
        if not marker.exists():return
        if json.loads(marker.read_text())['exit_code']!=0:
            atomic_json(directory/'_status.json',dict(status='prior_controller_failed',at=now()));return
        discovery=json.loads(args.discovery.read_text())
        ids=json.loads((ROOT/discovery['ids_path']).read_text())['esearchresult']['idlist']
        prior=set(json.loads(args.first_search.read_text())['esearchresult']['idlist'])
        todo=[pid for pid in ids if pid not in prior]
        for number,start in enumerate(range(0,len(todo),1000),2):
            if time.time()>=deadline:
                atomic_json(directory/'_status.json',dict(status='time_cap_checkpoint',next_wave=number,remaining=len(todo)-start,at=now()));return
            prefix=f'{args.wave_prefix}-{number:02d}'
            exit_marker=ROOT/'data/interim'/prefix/'_exit.json'
            if exit_marker.exists() and json.loads(exit_marker.read_text())['exit_code']==0:continue
            search=directory/f'_search-wave-{number:02d}.json'
            payload={'esearchresult':{'count':str(len(ids)),'idlist':todo[start:start+1000]}}
            atomic_json(search,payload)
            command=[sys.executable,'-u',str(ROOT/'scripts/acquire_pmc.py'),'--root',str(ROOT),
                '--search',str(search),'--run-id',prefix,'--config-dir',str(directory/f'_configs-wave-{number:02d}')]
            if args.versions:command.extend(['--versions',str(args.versions.resolve())])
            log=directory/f'_wave-{number:02d}.log'
            with log.open('ab') as output:
                child=subprocess.Popen(command,cwd=ROOT,stdout=output,stderr=subprocess.STDOUT)
                atomic_json(directory/'_status.json',dict(status='running',wave=number,pid=child.pid,
                    command=command,log=str(log.relative_to(ROOT)),at=now(),deadline=deadline,remaining_ids=len(todo)-start))
                code=child.wait()
            with (directory/'_exits.jsonl').open('a') as f:f.write(json.dumps(dict(wave=number,pid=child.pid,exit_code=code,at=now()))+'\n')
            if code:
                atomic_json(directory/'_status.json',dict(status='wave_failed',wave=number,exit_code=code,at=now()));return
        atomic_json(directory/'_status.json',dict(status='selected_id_waves_processed_with_terminal_exclusions',at=now(),scope=discovery['scope']))

if __name__=='__main__':main()
