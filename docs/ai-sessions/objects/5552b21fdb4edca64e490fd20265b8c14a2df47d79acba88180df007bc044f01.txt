"""Build, independently audit and activate one frozen canonical index.

Observation expiry preserves a live child and old active pointer. Existing
partial outputs are never restarted; all stage commands and PIDs are recorded.
"""
import argparse,json,os,re,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.canonical_activation import activate
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',required=True,type=Path);ap.add_argument('--run-id',required=True)
    ap.add_argument('--expected-active-run',required=True);ap.add_argument('--audit-output',required=True,type=Path)
    ap.add_argument('--max-hours',type=float,default=24);args=ap.parse_args()
    if not 0<args.max_hours<=24 or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,70}',args.run_id):
        ap.error('invalid run/time bound')
    audit_path=args.audit_output.resolve()
    if not audit_path.is_relative_to(ROOT/'docs/research'):ap.error('audit output outside research directory')
    work=ROOT/'data/interim'/(args.run_id+'-publication');deadline=time.monotonic()+args.max_hours*3600
    config_sha=file_hash(args.config);script_sha=file_hash(Path(__file__));completed=[]

    def report(state,**extra):
        atomic_json(work/'_status.json',dict(at=now(),pid=os.getpid(),run_id=args.run_id,status=state,
                    config_sha256=config_sha,script_sha256=script_sha,completed_stages=completed,
                    formal_R1=0,formal_R3=0,formal_R4=0,teacher_calls=0,cost=0,**extra))

    def execute(stage,command):
        log=work/('_'+stage+'.log')
        with log.open('w')as handle:
            child=subprocess.Popen(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=handle,stderr=subprocess.STDOUT)
        while child.poll()is None:
            report(stage,child_pid=child.pid,command=command,log=str(log.relative_to(ROOT)))
            if time.monotonic()>=deadline:
                report('observation_deadline_child_may_continue',stage=stage,child_pid=child.pid,command=command)
                return False
            time.sleep(10)
        if child.returncode:
            report('stage_failed',stage=stage,child_pid=child.pid,exit_code=child.returncode,log=str(log.relative_to(ROOT)))
            return False
        completed.append(stage);return True

    with lease(work/'_worker.lock'):
        try:
            manifest=ROOT/'data/manifests'/args.run_id/'consumption.json'
            if not manifest.exists():
                if ((ROOT/'data/manifests'/args.run_id).exists()
                        or(ROOT/'data/processed/acquisition-release'/args.run_id).exists()
                        or(ROOT/'data/interim'/args.run_id/'_worker.lock').exists()):
                    report('partial_output_requires_explicit_recovery');return
                command=[sys.executable,'-u',str(ROOT/'scripts/consolidate_indexes.py'),
                         '--config',str(args.config.resolve()),'--run-id',args.run_id]
                if not execute('building',command):return
            if not audit_path.exists():
                command=[sys.executable,'-u',str(ROOT/'scripts/audit_consolidated_index.py'),
                         '--config',str(args.config.resolve()),'--run-id',args.run_id,'--output',str(audit_path)]
                if not execute('independent_audit',command):return
            if file_hash(args.config)!=config_sha or file_hash(Path(__file__))!=script_sha:
                raise ValueError('publication implementation/config changed')
            pointer=activate(ROOT,args.run_id,audit_path,args.expected_active_run)
            report('activated_audited_engineering_index',pointer=pointer)
        except Exception as exc:
            report('activation_or_binding_failed',error=type(exc).__name__+': '+str(exc));raise


if __name__=='__main__':main()
