"""Consume future completed PMC waves through the existing licensed publisher.

Never restart an upstream worker or rewrite a partial output. Wait only while
the upstream controller has an actual OS lease. On observation expiry, retain
the child PID and let it finish. The wrapper does not activate global indices.
"""
import argparse
import json
import os
from pathlib import Path
import re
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
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',required=True,type=Path)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=24)
    args=ap.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,70}',args.run_id) or not 0<args.max_hours<=24:
        ap.error('invalid run/time bound')
    cfg=json.loads(args.config.read_text());config_sha=file_hash(args.config)
    prefix=cfg['wave_prefix']
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,60}',prefix):
        ap.error('invalid frozen wave prefix')
    directory=ROOT/'data/interim'/args.run_id;deadline=time.monotonic()+args.max_hours*3600
    active=list(cfg['baseline_corpora']);completed=[]

    def report(state,**extra):
        atomic_json(directory/'_status.json',dict(at=now(),run_id=args.run_id,pid=os.getpid(),status=state,
                    config_sha256=config_sha,completed=completed,formal_R1=0,formal_R3=0,formal_R4=0,
                    teacher_calls=0,cost=0,**extra))

    with lease(directory/'_worker.lock'):
        for wave in range(cfg['first_wave'],cfg['last_wave']+1):
            base=f'{prefix}-{wave:02d}';prior=base+'-index';output=base+'-licensed-v2-index'
            prior_manifest=ROOT/'data/manifests'/prior/'consumption.json'
            while not prior_manifest.exists():
                if time.monotonic()>=deadline:
                    report('observation_deadline',next_wave=wave);return
                alive=live_lease(ROOT/cfg['upstream_controller_lease'])
                if alive is not True:
                    report('missing_wave_without_verified_live_upstream',next_wave=wave,observed_lease=alive);return
                report('waiting_for_live_upstream_wave',next_wave=wave)
                time.sleep(20)
            prior_data=json.loads(prior_manifest.read_text())
            if prior_data['base_run']!=base+'-normalized' or prior_data['output_id']!=prior or prior_data.get('indexed_id_coverage')!=1.0:
                raise ValueError('upstream wave is not a complete matching index')
            final=ROOT/'data/manifests'/output/'consumption.json'
            if not final.exists():
                if (ROOT/'data/manifests'/output).exists() or (ROOT/'data/interim'/output/'_worker.lock').exists():
                    report('partial_output_requires_explicit_recovery',wave=wave,output_id=output);return
                if time.monotonic()>=deadline:
                    report('observation_deadline',next_wave=wave);return
                series=dict(schema_version='licensed-article-series-v1',dependency=cfg['dependency'],
                            dependency_supersedes=cfg['dependency_supersedes'],baseline_corpora=active,
                            article_config=cfg['article_config'],jobs=[dict(base_run=base+'-normalized',
                            output_id=output,supersedes=prior,
                            plan=cfg['upstream_directory']+f'/_configs-wave-{wave:02d}/pmc-fulltext.json',
                            source_ledger=f'data/manifests/{base}/sources.normalization.json')])
                series_path=directory/f'_series-wave-{wave:02d}.json'
                if series_path.exists():
                    raise FileExistsError('frozen wave series exists; inspect its child instead of restarting')
                atomic_json(series_path,series)
                command=[sys.executable,'-u',str(ROOT/'scripts/run_licensed_article_series.py'),'--config',str(series_path),
                         '--run-id',args.run_id+f'-{wave:02d}','--max-hours',str(min(24,(deadline-time.monotonic())/3600))]
                log=directory/f'_wave-{wave:02d}.log'
                with log.open('w') as handle:
                    child=subprocess.Popen(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=handle,stderr=subprocess.STDOUT)
                while child.poll() is None:
                    report('running_licensed_wave',wave=wave,child_pid=child.pid,command=command,log=str(log.relative_to(ROOT)))
                    if time.monotonic()>=deadline:
                        report('observation_deadline_child_may_continue',wave=wave,child_pid=child.pid,command=command);return
                    time.sleep(10)
                if child.returncode!=0 or not final.exists():
                    report('licensed_wave_failed_or_child_still_separately_running',wave=wave,child_pid=child.pid,
                           series_exit_code=child.returncode,series_status_ref=f'data/interim/{args.run_id}-{wave:02d}/_status.json');return
            result=json.loads(final.read_text());corpus=ROOT/'data/processed/acquisition-release'/output/'knowledge_corpus.jsonl'
            if result['base_run']!=base+'-normalized' or result['supersedes']!=[prior] or file_hash(corpus)!=result['corpus_sha256']:
                raise ValueError('completed licensed wave binding changed')
            active.append(dict(path=str(corpus.relative_to(ROOT)),sha256=result['corpus_sha256']))
            completed.append(dict(wave=wave,output_id=output,index_eligible_chunks=result['index_eligible_chunks'],
                                  corpus_sha256=result['corpus_sha256'],prior_corpus_sha256=result['prior_corpus_sha256']))
            report('wave_completed',wave=wave)
        report('declared_wave_range_processed')


if __name__=='__main__':
    main()
