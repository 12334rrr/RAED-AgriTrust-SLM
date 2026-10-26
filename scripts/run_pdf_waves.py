"""Normalize every terminal CGSpace document window with a pinned PDF runtime."""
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
from raed_agritrust.data_pipeline.inventory import atomic_json,now

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--window-prefix',required=True)
    ap.add_argument('--run-id',required=True);ap.add_argument('--pdf-python',type=Path,required=True)
    ap.add_argument('--max-hours',type=float,default=24);args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24]')
    directory=ROOT/'data/interim'/args.run_id;deadline=time.time()+3600*args.max_hours
    with lease(directory/'_worker.lock'):
        while time.time()<deadline:
            for source in sorted((ROOT/'data/manifests').glob(args.window_prefix+'-*/consumption.json')):
                source_run=source.parent.name
                if not (ROOT/'data/interim'/source_run/'_configs/assets.json').exists():continue
                run_id=source_run+'-pdf-pages-v1'
                if (ROOT/'data/manifests'/run_id/'consumption.json').exists():continue
                command=[sys.executable,'-u',str(ROOT/'scripts/normalize_cgspace_pdfs.py'),
                         '--source-run',source_run,'--run-id',run_id,'--pdf-python',str(args.pdf_python)]
                with (directory/('_'+source_run+'.log')).open('ab') as output:
                    child=subprocess.Popen(command,cwd=ROOT,stdout=output,stderr=subprocess.STDOUT)
                    atomic_json(directory/'_status.json',dict(status='normalizing_window',source_run=source_run,
                        command=command,pid=child.pid,at=now()))
                    code=child.wait()
                with (directory/'_exits.jsonl').open('a') as f:f.write(json.dumps(dict(source_run=source_run,pid=child.pid,exit_code=code,at=now()))+'\n')
                if code:
                    atomic_json(directory/'_status.json',dict(status='window_failed',source_run=source_run,exit_code=code,at=now()));raise SystemExit(code)
            atomic_json(directory/'_status.json',dict(status='waiting_for_terminal_document_windows',pid=os.getpid(),at=now()))
            time.sleep(30)
        atomic_json(directory/'_status.json',dict(status='time_cap_checkpoint',pid=os.getpid(),at=now()))
