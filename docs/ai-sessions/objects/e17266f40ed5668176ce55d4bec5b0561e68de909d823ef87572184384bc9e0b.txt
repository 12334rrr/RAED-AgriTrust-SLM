"""Publish source- and receipt-verified historical pesticide evaluation candidates."""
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


def read_rows(path):return [json.loads(l)for l in path.open()]


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--snapshot',required=True);a=p.parse_args()
 if not re.fullmatch('[a-z0-9-]{3,90}',a.snapshot):p.error('invalid snapshot ID')
 source=ROOT/'data/processed/codex-pesticide-preparation/codex-pesticide-20261117-01'
 repair=ROOT/'data/processed/codex-pesticide-quote-repair/codex-pesticide-quotes-20261117-01'
 queue=ROOT/'data/processed/pesticide-review-queue/pesticide-review-20261117-01'
 # Atomic JSONL replacements allow a coherent point-in-time read of each side.
 originals=read_rows(source/'results.jsonl');repaired=read_rows(repair/'results.jsonl')if(repair/'results.jsonl').exists()else[]
 originals_byid={r['id']:r for r in originals};combined=dict(originals_byid)
 inputs=json.loads((source/'inputs.json').read_text())['inputs']
 inputs+=json.loads((repair/'inputs.json').read_text())['inputs']
 for ref in inputs:verify_binding(ROOT,ref)
 for row in repaired:
  if row['id']not in originals_byid or digest(originals_byid[row['id']])!=row['prior_sha256']:raise ValueError('repair parent changed')
  combined[row['id']]=row
 records={r['id']:r for r in read_rows(queue/'records.jsonl')}
 receipts={};generated={}
 for path in sorted((source/'receipts').glob('*-generate.receipt.json')):
  if not re.fullmatch('[0-9a-f]{24}-generate.receipt.json',path.name):continue
  receipt=json.loads(path.read_text())
  if receipt['status']!='succeeded':continue
  verify_binding(ROOT,receipt['result']);receipts[str(path)]=binding(ROOT,path)
  receipts[receipt['result']['path']]=receipt['result']
  for item in json.loads((ROOT/receipt['result']['path']).read_text())['items']:generated.setdefault(item['id'],[]).append(item)
 # Future short-ID generation calls are verified through the reversible mapping.
 for path in sorted((source/'receipts').glob('*-generate.resolved.json')):
  saved=json.loads(path.read_text());raw=verified_resolution(ROOT,saved)
  receipts[str(path)]=binding(ROOT,path);receipts[saved['receipt']['path']]=saved['receipt'];receipts[saved['result']['path']]=saved['result']
  for item in raw['items']:generated.setdefault(item['id'],[]).append(item)
 out=ROOT/'data/eval/codex-pesticide-snapshots'/a.snapshot;out.mkdir(parents=True,exist_ok=False)
 accepted=[];quarantine=[];questions=set()
 for rid,row in combined.items():
  if row['state']!='model_reviewed_uncalibrated':quarantine.append(row);continue
  sample=deepcopy(row['sample'])
  for claim in sample['claims']:
   if records[rid]['text'][claim['start']:claim['end']]!=claim['quote']:raise ValueError('pesticide citation mismatch')
   claim.pop('start');claim.pop('end')
  if sample not in generated.get(rid,[]):raise ValueError('sample differs from actual generation')
  review_root=repair if rid in {r['id']for r in repaired} else source
  logical=review_root/'receipts'/f"{row['packet']}-review.resolved.json"
  if logical.exists():
   saved=json.loads(logical.read_text());reviews=verified_resolution(ROOT,saved)['items']
   receipts[str(logical)]=binding(ROOT,logical);receipts[saved['receipt']['path']]=saved['receipt'];receipts[saved['result']['path']]=saved['result']
  else:
   path=review_root/'receipts'/f"{row['packet']}-review.receipt.json"
   receipt=json.loads(path.read_text());verify_binding(ROOT,receipt['result'])
   if receipt['status']!='succeeded':raise ValueError('review incomplete')
   reviews=json.loads((ROOT/receipt['result']['path']).read_text())['items']
   receipts[str(path)]=binding(ROOT,path);receipts[receipt['result']['path']]=receipt['result']
  if row['review']not in reviews:raise ValueError('review differs from actual model reply')
  if not all(row['review'][k]is True for k in ('supported','agricultural','decision_valid')):raise ValueError('failed semantic review')
  question=''.join(sample['question'].split())
  if question in questions:quarantine.append(dict(row,reason='duplicate_question'));continue
  questions.add(question)
  candidate=dict(item_id=rid,question=sample['question'],answer_points=row['sample']['claims'],
      model_reference_answer=sample['answer'],answerability=sample['decision'],source_family=records[rid]['source_family'],
      paraphrase_cluster=rid,context=records[rid]['text'],source=records[rid],dimensions=row['labels'],
      split='test',pesticide_safety=True,jurisdiction='United Kingdom; supplied historical notice only',
      current_registration_verified=False,review_provenance=row['review'],review_status='model_assisted_uncalibrated',
      expert_basis=None,formal_R4_qualified=False)
  candidate['row_sha256']=digest(candidate);accepted.append(candidate)
 for name,rows in (('items.jsonl',accepted),('quarantine.jsonl',quarantine),('source-results.jsonl',originals),('repair-results.jsonl',repaired)):
  with(out/name).open('w')as stream:
   for row in rows:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
 for row in read_rows(out/'items.jsonl'):
  sha=row.pop('row_sha256')
  if digest(row)!=sha:raise ValueError('export hash mismatch')
 dump(out/'report.json',dict(source_processed=len(originals),repair_processed=len(repaired),candidates=len(accepted),
      quarantine=len(quarantine),families=len({r['source_family']for r in accepted}),
      decisions=Counter(r['answerability']for r in accepted),dimensions=Counter(d for r in accepted for d in r['dimensions']),
      all_rows_loaded=True,model_receipts_verified=True,formal_R4_qualified=0,
      limitation='historical UK document interpretation; no current prescribing or independent gold calibration'))
 dump(out/'manifest.json',dict(version='historical-pesticide-model-candidates-v1',
      inputs=inputs+[binding(ROOT,Path(__file__)),*receipts.values()],
      outputs=[binding(ROOT,path)for path in sorted(out.iterdir())]))
 print(json.dumps(dict(snapshot=a.snapshot,candidates=len(accepted),quarantine=len(quarantine))))


if __name__=='__main__':main()
