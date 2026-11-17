"""License-review completed acquisition waves serially using current frozen baselines."""
import argparse
from pathlib import Path
import json
import re
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding,verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json,now

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--acquisition-run',required=True)
p.add_argument('--run-id',required=True)
a=p.parse_args()
if any(not re.fullmatch('[a-z0-9-]{3,70}',s)for s in (a.acquisition_run,a.run_id)):p.error('invalid run ID')
work=ROOT/'data/interim'/a.run_id;work.mkdir(exist_ok=True)
upstream=ROOT/'data/interim'/a.acquisition_run
cfg_path=ROOT/'configs/acquisition/global-expansion-20261024/frozen-selection-41-wiki-sections-20261103.json'
frozen=json.loads(cfg_path.read_text())
baselines=[dict(path=r['path'],sha256=r['sha256'])for r in frozen['inputs']]
config_ref=binding(ROOT,cfg_path)
completed=[]

def report(state,**kw):atomic_json(work/'_status.json',dict(status=state,at=now(),completed=completed,**kw))

with lease(work/'_worker.lock'):
 wave=1
 while True:
  verify_binding(ROOT,config_ref)
  base=a.acquisition_run+f'-w{wave:03d}'
  previous=ROOT/'data/manifests'/(base+'-index')/'consumption.json'
  while not previous.exists():
   if live_lease(upstream/'_controller.lock') is not True:
    report('upstream_terminal_or_failed',waiting_for=base);raise SystemExit(0)
   report('waiting_for_live_acquisition',waiting_for=base);time.sleep(30)
  output=base+'-licensed-index'
  final=ROOT/'data/manifests'/output/'consumption.json'
  if not final.exists():
   if (ROOT/'data/manifests'/output).exists():
    report('partial_output_requires_recovery',output=output);raise SystemExit(1)
   cfg=dict(schema_version='licensed-article-release-v2',baseline_corpora=baselines,
       terms_evidence='data/manifests/article-open-license-terms-20261026-01/evidence.json',
       index_shards=8,reserve_bytes=20*2**30,
       additional_risk_pattern=r'\b(?:pesticides?|herbicides?|insecticides?|fungicides?|LD50)\b')
   path=work/f'_license-{wave:03d}.json';atomic_json(path,cfg)
   command=[sys.executable,'-u',str(ROOT/'scripts/release_licensed_articles.py'),
       '--base-run',base+'-normalized','--output-id',output,'--supersedes',base+'-index',
       '--plan',str(upstream/f'_configs-{wave:03d}'/'pmc-fulltext.json'),
       '--source-ledger',f'data/manifests/{base}/sources.normalization.json','--config',str(path)]
   with (work/f'_license-{wave:03d}.log').open('a') as log:
    process=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    report('licensing_wave',wave=wave,child_pid=process.pid)
    code=process.wait()
   if code:report('license_worker_failed',wave=wave,exit_code=code);raise SystemExit(code)
  result=json.loads(final.read_text())
  corpus=f'data/processed/acquisition-release/{output}/knowledge_corpus.jsonl'
  baselines.append(dict(path=corpus,sha256=result['corpus_sha256']))
  completed.append(dict(wave=wave,output=output,index_candidates=result['index_eligible_chunks'],
                        manifest=binding(ROOT,final)))
  report('wave_licensed',wave=wave)
  wave+=1
