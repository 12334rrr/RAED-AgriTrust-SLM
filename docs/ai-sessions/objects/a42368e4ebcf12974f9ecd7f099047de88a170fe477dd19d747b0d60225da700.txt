"""Recheck cross-cell literal quotes in a separate, resumable review product."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.codex_recovery import archive_failed_attempts,recovery_delay
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.pesticide_row_quotes import locate_quote
import run_codex_pesticide_preparation as pesticide


def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--run-id',required=True);p.add_argument('--source-run',required=True)
 p.add_argument('--model',default='gpt-6.1-sol');a=p.parse_args()
 if any(not re.fullmatch('[a-z0-9-]{3,90}',v)for v in (a.run_id,a.source_run)):p.error('invalid run ID')
 source=ROOT/'data/processed/codex-pesticide-preparation'/a.source_run
 queue=ROOT/'data/processed/pesticide-review-queue/pesticide-review-20261117-01'
 m=json.loads((queue/'manifest.json').read_text())
 for ref in m['inputs']+m['outputs']:verify_binding(ROOT,ref)
 records={r['id']:r for r in map(json.loads,(queue/'records.jsonl').open())}
 out=ROOT/'data/processed/codex-pesticide-quote-repair'/a.run_id
 out.mkdir(parents=True,exist_ok=True);(out/'receipts').mkdir(exist_ok=True)
 inputs=[binding(ROOT,queue/'manifest.json'),binding(ROOT,source/'inputs.json'),binding(ROOT,Path(__file__)),
         binding(ROOT,ROOT/'src/raed_agritrust/pesticide_row_quotes.py'),
         binding(ROOT,ROOT/'src/raed_agritrust/codex_aliases.py'),binding(ROOT,Path(pesticide.__file__))]
 if (out/'inputs.json').exists():
  saved=json.loads((out/'inputs.json').read_text())
  if saved['inputs']!=inputs:raise ValueError('repair producer changed; use a new run')
 else:dump(out/'inputs.json',dict(inputs=inputs,scope='literal row evidence; separately reviewed historical test candidates'))
 for stage in ('generation','review'):dump(out/f'{stage}.schema.json',pesticide.codex.schema(stage=='review'))
 pesticide.codex.CHECK += (' 每条claim必须由它绑定的逐字quote和同一行/表头直接支撑；'
  '仅指向Other restriction而未引出实际限制的引文不能支撑脚注数值。'
  '完整页的其他作物行不能用来补足指定行。短数值允许，但其列、单位和主语必须唯一确定。')
 done={};path=out/'results.jsonl'
 if path.exists():done={r['id']:r for r in map(json.loads,path.open())}
 attempt=0
 with lease(out/'worker.lock'):
  while True:
   original=[json.loads(l)for l in (source/'results.jsonl').open()]if(source/'results.jsonl').exists()else[]
   todo=[r for r in original if r.get('reason')=='quote_outside_selected_row_or_header' and r['id']not in done][:8]
   if todo:
    passed=[];prior={r['id']:r for r in todo}
    for r in todo:
     item=deepcopy(r['sample'])
     try:
      for claim in item['claims']:claim.update(locate_quote(records[r['id']],claim['quote']))
     except ValueError as error:
      done[r['id']]=dict(id=r['id'],state='quarantine',reason=str(error),prior_sha256=digest(r),sample=item)
     else:passed.append(item)
    if passed:
     data=[dict(id=i['id'],source=records[i['id']]['text'],selected_row=records[i['id']]['selected_row'],sample=i)for i in passed]
     packet=digest(data)[:24]
     try:response=invoke_resolved(pesticide.codex.invoke,ROOT,out,packet,'review',data,a.model,'http://127.0.0.1:7890')
     except RuntimeError as error:
      attempt+=1;archive_failed_attempts(out/'receipts')
      delay=recovery_delay(str(error),datetime.now(timezone.utc).isoformat(),datetime.now(timezone.utc),attempt)
      dump(out/'status.json',dict(status='retry_wait',reason=str(error),delay=delay,completed=len(done)))
      for offset in range(0,delay,30):time.sleep(min(30,delay-offset))
      continue
     for review in response['items']:
      item=next(i for i in passed if i['id']==review['id']);rid=item['id']
      accepted=all(review[k]is True for k in ('supported','agricultural','decision_valid'))
      done[rid]=dict(id=rid,state='model_reviewed_uncalibrated'if accepted else'quarantine',
         sample=item,review=review,source=records[rid],packet=packet,prior_sha256=digest(prior[rid]),
         split='test',labels=['numeric_unit','condition_timeliness'],pesticide_safety=True,formal_R4_qualified=False)
    with (out/'results.jsonl.part').open('w')as f:
     for r in done.values():f.write(json.dumps(r,ensure_ascii=False)+'\n')
    (out/'results.jsonl.part').replace(path)
    counts=Counter(r['state']for r in done.values())
    dump(out/'status.json',dict(status='running',completed=len(done),counts=counts,formal_R4_qualified=0))
    print(json.dumps(dict(completed=len(done),counts=counts)),flush=True)
   else:
    status=json.loads((source/'status.json').read_text())if(source/'status.json').exists()else{}
    if status.get('status')=='source_queue_processed':
     dump(out/'status.json',dict(status='source_queue_processed',completed=len(done),counts=Counter(r['state']for r in done.values()),formal_R4_qualified=0))
     dump(out/'manifest.json',dict(inputs=inputs+[binding(ROOT,source/'results.jsonl')],
          outputs=[binding(ROOT,f)for f in sorted(out.rglob('*'))if f.is_file()and f.name not in ('manifest.json','worker.lock')]))
     break
    time.sleep(30)


if __name__=='__main__':main()
