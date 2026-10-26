"""Serial replacement releases with completed provenance-aware baselines.

The supervisor never rewrites a completed/failed output or restarts a live
child. A time limit ends observation, preserving any child and its handle.
"""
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
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--config',type=Path,required=True);ap.add_argument('--run-id',required=True);ap.add_argument('--max-hours',type=float,default=24);args=ap.parse_args()
    cfg=json.loads(args.config.read_text());directory=ROOT/'data/interim'/args.run_id;deadline=time.monotonic()+args.max_hours*3600
    status_path=directory/'_status.json'
    def report(state,**extra):atomic_json(status_path,dict(at=now(),status=state,run_id=args.run_id,config_sha256=file_hash(args.config),formal_R1=0,formal_R3=0,formal_R4=0,teacher_calls=0,cost=0,**extra))
    with lease(directory/'_worker.lock'):
        dependency=cfg['dependency'];dep=ROOT/'data/manifests'/dependency/'consumption.json'
        while not dep.exists():
            live=live_lease(ROOT/'data/interim'/dependency/'_worker.lock')
            if live is not True:report('dependency_not_completed_without_live_lease',dependency=dependency);return
            report('waiting_for_live_dependency',dependency=dependency)
            if time.monotonic()>=deadline:report('observation_deadline',dependency=dependency);return
            time.sleep(15)
        restored=json.loads(dep.read_text());assert restored['supersedes']==[cfg['dependency_supersedes']]
        active=[dict(path=r['path'],sha256=r['sha256']) for r in cfg['baseline_corpora'] if cfg['dependency_supersedes'] not in Path(r['path']).parts]
        active.append(dict(path=f'data/processed/acquisition-release/{dependency}/knowledge_corpus.jsonl',sha256=restored['corpus_sha256']))
        completed=[]
        for job in cfg['jobs']:
            prior=job['supersedes'];output=job['output_id'];path=ROOT/'data/manifests'/output/'consumption.json'
            if not path.exists():
                if (ROOT/'data/manifests'/output).exists() or (ROOT/'data/interim'/output/'_worker.lock').exists():
                    report('existing_output_requires_explicit_recovery',output_id=output,completed=completed);return
                run_cfg={**cfg['article_config'],'baseline_corpora':[r for r in active if prior not in Path(r['path']).parts]}
                config=directory/('_config-'+output+'.json');atomic_json(config,run_cfg)
                command=[sys.executable,'-u',str(ROOT/'scripts/release_licensed_articles.py'),'--base-run',job['base_run'],'--output-id',output,'--supersedes',prior,'--plan',job['plan'],'--source-ledger',job['source_ledger'],'--config',str(config)]
                log=directory/('_'+output+'.log')
                with log.open('w') as handle:child=subprocess.Popen(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=handle,stderr=subprocess.STDOUT)
                while child.poll() is None:
                    report('running_serial_replacement',output_id=output,pid=child.pid,command=command,log=str(log.relative_to(ROOT)),completed=completed)
                    if time.monotonic()>=deadline:report('observation_deadline_child_may_continue',output_id=output,pid=child.pid,command=command,completed=completed);return
                    time.sleep(10)
                if child.returncode!=0:report('child_failed',output_id=output,exit_code=child.returncode,log=str(log.relative_to(ROOT)),completed=completed);return
            result=json.loads(path.read_text());assert result['base_run']==job['base_run'] and result['supersedes']==[prior]
            corpus=f'data/processed/acquisition-release/{output}/knowledge_corpus.jsonl';assert file_hash(ROOT/corpus)==result['corpus_sha256']
            active=[r for r in active if prior not in Path(r['path']).parts];active.append(dict(path=corpus,sha256=result['corpus_sha256']))
            completed.append(dict(output_id=output,index_eligible_chunks=result['index_eligible_chunks'],corpus_sha256=result['corpus_sha256']))
        report('series_completed',completed=completed,active_corpora=active)


if __name__=='__main__':main()
