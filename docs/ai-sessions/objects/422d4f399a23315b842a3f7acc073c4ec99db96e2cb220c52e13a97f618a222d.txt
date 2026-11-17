"""Publish and independently verify an immutable snapshot of a live Codex queue."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.codex_aliases import verified_resolution
import run_codex_data_preparation as producer

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--run-id',required=True)
p.add_argument('--snapshot',required=True)
a=p.parse_args()
if any(not re.fullmatch('[a-z0-9-]{3,90}',s)for s in (a.run_id,a.snapshot)):p.error('invalid run IDs')
source=ROOT/'data/processed/codex-preparation'/a.run_id
out=ROOT/'data/processed/codex-preparation-snapshots'/a.snapshot
out.mkdir(parents=True,exist_ok=False)
inputs=json.loads((source/'inputs.json').read_text())
for ref in inputs['inputs']:verify_binding(ROOT,ref)
db=sqlite3.connect((source/'jobs.sqlite').as_uri()+'?mode=ro',uri=True)
db.execute('BEGIN')
receipts={};counts={}
try:
 for cid,state,result in db.execute("SELECT id,state,result FROM jobs WHERE state<>'pending'"):
  counts[state]=counts.get(state,0)+1
  row=json.loads(result)
  if state!='model_supported_uncalibrated':continue
  packet=row['packet']
  for stage in ('generate','review'):
   path=source/'receipts'/f'{packet}-{stage}.receipt.json'
   resolved=source/'receipts'/f'{packet}-{stage}.resolved.json'
   if resolved.exists():
    saved=json.loads(resolved.read_text())
    output=verified_resolution(ROOT,saved)['items']
    receipts[str(resolved)]=binding(ROOT,resolved)
    path=ROOT/saved['receipt']['path']
    receipt=json.loads(path.read_text())
   else:
    receipt=json.loads(path.read_text());verify_binding(ROOT,receipt['result'])
    output=json.loads((ROOT/receipt['result']['path']).read_text())['items']
   if receipt['status']!='succeeded':raise ValueError('incomplete receipt')
   target=next((i for i in output if i['id']==cid),None)
   if target is None:raise ValueError('missing real model result')
   expected=json.loads(json.dumps(row['sample']if stage=='generate'else row['review']))
   if stage=='generate':
    for c in expected['claims']:c.pop('start',None);c.pop('end',None)
   if target!=expected:raise ValueError('persisted result differs from model receipt')
   receipts[str(path)]=binding(ROOT,path)
   receipts[receipt['result']['path']]=receipt['result']
 shutil.copyfile(source/'inputs.json',out/'inputs.json')
 producer.export(out,db)
finally:db.rollback();db.close()
seen=set();questions=set();loaded=0;batches=0;batch=[]
with (out/'messages.jsonl').open() as stream:
 for line in stream:
  row=json.loads(line);sha=row.pop('sample_sha256')
  if digest(row)!=sha:raise ValueError('sample hash mismatch')
  if row['sample_id'] in seen:raise ValueError('duplicate source')
  seen.add(row['sample_id'])
  q=''.join(row['messages'][1]['content'].split('\n证据：')[0].split())
  if q in questions:raise ValueError('duplicate question')
  questions.add(q)
  for c in row['claims']:
   if row['context']['text'][c['start']:c['end']]!=c['quote']:raise ValueError('citation mismatch')
  batch.append(row);loaded+=1
  if len(batch)==32:batches+=1;batch=[]
if batch:batches+=1
if loaded!=counts.get('model_supported_uncalibrated',0):raise ValueError('snapshot count mismatch')
dump(out/'verification.json',dict(loaded=loaded,batches=batches,last_batch=len(batch),counts=counts,
     model_receipts_verified=True,formal_R3_qualified=0))
manifest=json.loads((out/'export-manifest.json').read_text())
manifest['inputs'].extend([binding(ROOT,ROOT/'src/raed_agritrust/codex_aliases.py'),binding(ROOT,source/'inputs.json'),binding(ROOT,Path(__file__)),*receipts.values()])
manifest['outputs']=[binding(ROOT,p)for p in sorted(out.iterdir())if p.name!='export-manifest.json']
dump(out/'export-manifest.json',manifest)
print(json.dumps(dict(snapshot=str(out),loaded=loaded,counts=counts)))
