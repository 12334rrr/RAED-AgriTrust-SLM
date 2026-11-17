"""Prepare held-out historical pesticide-document questions via Codex, never train QA."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest
import run_codex_data_preparation as codex

codex.GEN=('针对每个id指定的selected_row，写一条独立可理解的中文农药剂量、单位、用法限制或时间证据阅读题。'
 '这是历史英国授权文件解读，不是当前施药处方。题干明确引用所给公告标识/英国历史档案语境和指定作物。'
 '按原表单位解释单次最大值与累计值/次数/时点的区别，保留脚注条件，不推断现行登记。'
 '只依据所给表格原文。回答简短，每题1至2个核心claim。quote从指定行或表头逐字复制，可短至一个数值，'
 '程序将绑定完整行和列坐标。正文引用不能抹去表格空白或换行。证据不足则澄清，不能猜配方、靶标或安全间隔。'
 '若指定行无法解释则skip=true。')
codex.CHECK=('按指定原始表格行及完整表头核对问题、数值、单位、作物、次数、时间和脚注。'
 '题干须是英国给定历史文件的解读，不能宣称当前有效或直接推荐施用。'
 'supported仅当全部结论与指定行相符，agricultural表示有农药安全阅读价值，decision_valid表示回答/澄清选择合理。'
 '特别核查制剂量/有效成分量、单次/累计、剂量/次数混淆。解释不足或越界一律false。')


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);p.add_argument('--model',default='gpt-6-astra');a=p.parse_args()
 if not re.fullmatch('[a-z0-9-]{3,90}',a.run_id):p.error('invalid run ID')
 source=ROOT/'data/processed/pesticide-review-queue/pesticide-review-20261117-01'
 m=json.loads((source/'manifest.json').read_text())
 for ref in m['inputs']+m['outputs']:verify_binding(ROOT,ref)
 records=[json.loads(l)for l in (source/'records.jsonl').open()]
 out=ROOT/'data/processed/codex-pesticide-preparation'/a.run_id;out.mkdir(parents=True,exist_ok=True)
 (out/'receipts').mkdir(exist_ok=True)
 if not(out/'generation.schema.json').exists():
  dump(out/'generation.schema.json',codex.schema());dump(out/'review.schema.json',codex.schema(True))
  dump(out/'inputs.json',dict(inputs=[binding(ROOT,source/'manifest.json'),binding(ROOT,Path(__file__)),binding(ROOT,Path(codex.__file__)),*m['outputs']],formal_R4_qualified=0))
 results={}
 path=out/'results.jsonl'
 if path.exists():
  results={r['id']:r for r in map(json.loads,path.open())}
 with lease(out/'worker.lock'):
  for start in range(0,len(records),8):
   batch=records[start:start+8]
   if all(r['id']in results for r in batch):continue
   key=digest([r['id']for r in batch])[:24]
   data=[dict(id=r['id'],text=r['text'],selected_row=r['selected_row'],attribution=r['attribution'],notice_keys=[o['notice_key']for o in r['source_occurrences']])for r in batch]
   generated=codex.invoke(out,key,'generate',data,a.model,'http://127.0.0.1:7890')
   items=generated.get('items',[])
   if len(items)!=len(batch)or{r['id']for r in items}!={r['id']for r in batch}:raise ValueError('pesticide batch IDs differ')
   originals={r['id']:r for r in batch};passed=[]
   for item in items:
    row=originals[item['id']];reason=None
    if item['skip']:reason='teacher_skipped'
    elif not item['question'].strip()or not item['answer'].strip()or not 1<=len(item['claims'])<=2:reason='incomplete_qa'
    else:
     for claim in item['claims']:
      quote=claim['quote'];spans=row['selected_row']['cell_spans']+row['selected_row']['header_spans']
      matching=[s for s in spans if quote and quote in s['quote']]
      if not matching:reason='quote_outside_selected_row_or_header';break
      span=matching[0];a0=span['start']+span['quote'].index(quote)
      claim['start']=a0;claim['end']=a0+len(quote)
      if row['text'][a0:claim['end']]!=quote:raise ValueError('pesticide citation mismatch')
    if reason:results[item['id']]=dict(id=item['id'],state='quarantine',reason=reason,sample=item)
    else:passed.append(item)
   if passed:
    review_data=[dict(id=i['id'],source=originals[i['id']]['text'],selected_row=originals[i['id']]['selected_row'],sample=i)for i in passed]
    reviewed=codex.invoke(out,key,'review',review_data,a.model,'http://127.0.0.1:7890')
    reviews=reviewed.get('items',[])
    if len(reviews)!=len(passed)or{r['id']for r in reviews}!={r['id']for r in passed}:raise ValueError('pesticide review IDs differ')
    byid={r['id']:r for r in reviews}
    for item in passed:
     review=byid[item['id']];accepted=all(review[k]is True for k in ('supported','agricultural','decision_valid'))
     results[item['id']]=dict(id=item['id'],state='model_reviewed_uncalibrated'if accepted else'quarantine',
       sample=item,review=review,source=originals[item['id']],split='test',packet=key,
       labels=['numeric_unit','condition_timeliness'],pesticide_safety=True,formal_R4_qualified=False)
   with (out/'results.jsonl.part').open('w') as f:
    for r in results.values():f.write(json.dumps(r,ensure_ascii=False)+'\n')
   (out/'results.jsonl.part').replace(path)
   counts=Counter(r['state']for r in results.values())
   dump(out/'status.json',dict(status='running',completed=len(results),target=len(records),counts=counts,formal_R4_qualified=0))
   print(json.dumps(dict(completed=len(results),counts=counts)),flush=True)
  counts=Counter(r['state']for r in results.values())
  dump(out/'status.json',dict(status='source_queue_processed',completed=len(results),target=len(records),counts=counts,formal_R4_qualified=0))
  dump(out/'manifest.json',dict(version='codex-historical-pesticide-candidates-v1',inputs=json.loads((out/'inputs.json').read_text())['inputs'],
      outputs=[binding(ROOT,p)for p in sorted(out.rglob('*'))if p.is_file()and p.name not in('worker.lock','manifest.json')]))


if __name__=='__main__':main()
