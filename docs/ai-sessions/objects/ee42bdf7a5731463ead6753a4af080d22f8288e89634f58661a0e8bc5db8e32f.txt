"""Bounded local supervisor for already frozen public plans; no app automation.

Each worker exits during host cooling. The supervisor records PID/command/log/
exit code and checks durable SQLite eligibility. A time cap saves a checkpoint.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--plans',nargs='+',type=Path,required=True)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=8)
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24] hours')
    directory=ROOT/'data/interim'/args.run_id
    deadline=time.time()+args.max_hours*3600
    with lease(directory/'_supervisor.lock'):
        while time.time()<deadline:
            actionable=False;future=[]
            for path in args.plans:
                plan=json.loads(path.read_text());dbpath=ROOT/'data/interim'/plan['run_id']/'_queue.sqlite'
                lock_path=dbpath.parent/'_worker.lock'
                if lock_path.exists():
                    import fcntl
                    with lock_path.open('a+') as lock_file:
                        try:
                            fcntl.flock(lock_file,fcntl.LOCK_EX|fcntl.LOCK_NB)
                            fcntl.flock(lock_file,fcntl.LOCK_UN)
                        except BlockingIOError:
                            future.append(time.time()+30)
                            continue
                if dbpath.exists():
                    db=sqlite3.connect(dbpath)
                    rows=db.execute("""SELECT max(o.next_retry,s.next_retry) FROM object o
                      JOIN source s ON s.id=o.source_id WHERE o.state IN ('queued','retry_wait')
                      AND o.attempts<? AND s.blocked=0""",(plan['max_attempts'],)).fetchall()
                    db.close()
                    if not rows:continue
                    next_at=min(r[0] for r in rows)
                    if next_at>time.time():future.append(next_at);continue
                actionable=True
                command=[sys.executable,'-u',str(ROOT/'scripts/run_public_acquisition.py'),'--root',str(ROOT),'--plan',str(path.resolve())]
                log=directory/('_'+plan['run_id']+'.log')
                atomic_json(directory/'_status.json',dict(pid=os.getpid(),status='running',active_plan=str(path),
                    command=command,log=str(log.relative_to(ROOT)),deadline=deadline,at=now()))
                with log.open('ab') as f:
                    child=subprocess.Popen(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
                    atomic_json(directory/'_child.json',dict(pid=child.pid,command=command,at=now()))
                    code=child.wait()
                with (directory/'_exits.jsonl').open('a') as f:
                    f.write(json.dumps(dict(command=command,pid=child.pid,exit_code=code,at=now()))+'\n')
                if code:
                    atomic_json(directory/'_status.json',dict(pid=os.getpid(),status='worker_failed',exit_code=code,at=now()))
                    return
                state=json.loads((dbpath.parent/'_status.json').read_text())
                if state['status']=='blocked_by_resource':
                    atomic_json(directory/'_status.json',dict(pid=os.getpid(),status='blocked_by_resource',at=now()))
                    return
            if not actionable and not future:
                atomic_json(directory/'_status.json',dict(pid=os.getpid(),status='no_currently_executable_objects',at=now()))
                return
            atomic_json(directory/'_status.json',dict(pid=os.getpid(),status='cooling_or_between_waves',next_retry_at=min(future) if future else None,deadline=deadline,at=now()))
            time.sleep(min(30,max(1,deadline-time.time())))
        atomic_json(directory/'_status.json',dict(pid=os.getpid(),status='time_cap_checkpoint',at=now()))

if __name__=='__main__':main()
