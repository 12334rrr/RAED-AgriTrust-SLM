"""Freeze and replay real rank-blind model qrels; never infer formal Hit@5."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.codex_aliases import verified_resolution
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.model_qrels import agreed_judgment


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--snapshot',required=True);a=p.parse_args()
 if not re.fullmatch('[a-z0-9-]{3,90}',a.snapshot):p.error('invalid snapshot ID')
 source=ROOT/'data/processed/codex-retrieval-review/codex-retrieval-20261117-01'
 inputs=json.loads((source/'inputs.json').read_text())
 for ref in inputs['inputs']+inputs['outputs']:verify_binding(ROOT,ref)
 records={r['annotation_id']:r for r in map(json.loads,(source/'sources.jsonl').open())}
 results=[json.loads(l)for l in(source/'results.jsonl').open()]
 if len({r['annotation_id']for r in results})!=len(results):raise ValueError('duplicate model qrel')
 refs={};validated=[];quarantine=[]
 for row in results:
  item=records[row['annotation_id']]
  if row['input_sha256']!=digest(item):raise ValueError('source pair changed')
  replies=[]
  for stage in ('generate','review'):
   path=source/'receipts'/f"{row['packet']}-{stage}.resolved.json"
   saved=json.loads(path.read_text());reply=verified_resolution(ROOT,saved)
   refs[str(path)]=binding(ROOT,path);refs[saved['receipt']['path']]=saved['receipt'];refs[saved['result']['path']]=saved['result']
   replies.append(next(i for i in reply['items']if i['id']==row['annotation_id']))
  for name,actual in zip(('first','second'),replies):
   expected=deepcopy(row['review'][name]);expected.pop('start',None);expected.pop('end',None)
   if expected!=actual:raise ValueError('persisted qrel differs from model receipt')
  if row['review'].get('review_status')=='quarantine':quarantine.append(row);continue
  checked=agreed_judgment(item['record']['text'],*replies)
  if checked!=row['review']:raise ValueError('qrel rule replay differs')
  (validated if checked['relevance']is not None else quarantine).append(row)
 out=ROOT/'data/processed/codex-retrieval-snapshots'/a.snapshot;out.mkdir(parents=True,exist_ok=False)
 for name,rows in [('model-qrels.jsonl',validated),('quarantine.jsonl',quarantine),('source-results.jsonl',results)]:
  with(out/name).open('w')as f:
   for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
 # Load every exported row through its real JSON consumer and recheck the count.
 loaded=sum(1 for l in(out/'model-qrels.jsonl').open()if isinstance(json.loads(l),dict))
 if loaded!=len(validated):raise ValueError('export row count changed')
 dump(out/'report.json',dict(processed=len(results),model_qrels=len(validated),quarantine=len(quarantine),
      full_pool=1080,prepared_scope=inputs['counts']['prepared'],scope_excluded=inputs['counts']['excluded'],
      grades=Counter(str(r['review']['relevance'])for r in validated),split=Counter(r['split']for r in validated),
      all_rows_loaded=True,model_receipts_verified=True,formal_R2_queries=0,hit_at_5=None,
      limitation='incomplete constructed pool; same-model blind judgments; no independent gold, query answerability or outside-pool audit'))
 dump(out/'manifest.json',dict(inputs=[binding(ROOT,source/'inputs.json'),binding(ROOT,Path(__file__)),*refs.values()],
      outputs=[binding(ROOT,p)for p in sorted(out.iterdir())]))
 print(json.dumps(dict(snapshot=a.snapshot,loaded=loaded,quarantine=len(quarantine))))


if __name__=='__main__':main()
