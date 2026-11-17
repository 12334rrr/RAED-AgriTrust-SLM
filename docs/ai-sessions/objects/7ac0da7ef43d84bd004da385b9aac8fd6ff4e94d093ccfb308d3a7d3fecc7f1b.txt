"""Review permitted PMC consultation pairs blindly; keep expert qrels untouched."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.codex_recovery import archive_failed_attempts,recovery_delay
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.model_qrels import agreed_judgment
from raed_agritrust.retrieval_annotation_pool import item_signature
from raed_agritrust.selection_view import unpack
from raed_agritrust.source_math import parent_findings,overlap_findings
import run_codex_data_preparation as codex

TASK=('你是农业咨询检索证据的盲标注器，输入没有检索排名。按每个独立query和指定原文text标relevance：'
 '0无关或仅主题词相同且没有支持；1直接支持回答的必要子问题但条件或覆盖不全；2能在已知条件下直接支撑回答。'
 '不得用常识补证，不因资料来自论文就判相关，不将研究结果推广到未给定对象、地区或时期。'
 '正例给text中至少12字符的连续逐字quote；0的quote必须为空。说明具体支持范围与缺少条件。'
 '只判断所给片段，不能从未提供上下文推断；不生成施药建议，不宣称金标、来源授权或正式验收。')
codex.GEN=TASK
codex.CHECK=TASK+' 独立重新尝试否证这段证据能支持该问题；没有另一标注者的结果，不能推测其答案。'


def schema():
 fields=dict(id={'type':'string'},relevance={'type':'integer','enum':[0,1,2]},quote={'type':'string'},reason={'type':'string'})
 return dict(type='object',properties={'items':dict(type='array',items=dict(type='object',properties=fields,required=list(fields),additionalProperties=False))},required=['items'],additionalProperties=False)


def prepare(out):
 source=ROOT/'data/processed/retrieval-review/retrieval-review-20261104-01'
 manifest=json.loads((source/'manifest.json').read_text())
 for ref in manifest['outputs']:verify_binding(ROOT,ref)
 refs=[binding(ROOT,source/'manifest.json'),*manifest['outputs'],binding(ROOT,Path(__file__)),
       binding(ROOT,ROOT/'src/raed_agritrust/model_qrels.py'),binding(ROOT,ROOT/'src/raed_agritrust/codex_aliases.py'),binding(ROOT,Path(codex.__file__))]
 rows=[json.loads(l)for l in (source/'evidence-review.jsonl').open()]
 dbs={};parents={};prepared=[];excluded=[]
 try:
  for item in rows:
   if item_signature(item)!=item['item_sha256']:raise ValueError('source pair changed')
   row=item['record'];reason=None
   if row.get('license')!='CC-BY-4.0'or not row['source_id'].startswith('pmc-'):
    reason='external_processing_scope_not_established_for_this_source'
   elif row['split']not in('dev','test')or row['split']!=item['source_split']or row['split']!=item['query']['split']:
    raise ValueError('retrieval annotation split changed')
   else:
    md=row['context_metadata_provenance'];key=(md['parent_reference']['path'],md['parent_record_id'])
    if key not in parents:
     path=ROOT/key[0]
     if path not in dbs:dbs[path]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
     found=dbs[path].execute('SELECT payload FROM records WHERE rid=?',(key[1],)).fetchone()
     if found is None:raise ValueError('missing original parent')
     parent=unpack(found[0]);findings,rawref=parent_findings(ROOT,parent);refs.append(rawref)
     raw=ROOT/rawref['path'];tree=ET.parse(raw).getroot()
     permissions=[n for n in tree.findall('./front/article-meta/permissions/license')if any('creativecommons.org/licenses/by/4.0'in v for e in n.iter()for v in e.attrib.values())]
     parents[key]=(parent,findings,ET.tostring(permissions[0],encoding='unicode')if permissions else None)
    parent,math,permission=parents[key]
    if (parent['content']['text'][row['char_start']:row['char_end']]!=row['text']or
       text_hash(row['text'])!=row['text_sha256']or text_hash(parent['content']['text'])!=row['doc_version']or parent['source_hash']!=row['source_hash']):
     raise ValueError('retrieval source span/hash changed')
    if permission is None:reason='primary_permission_unresolved'
    elif overlap_findings(row,math):reason='source_math_requires_review'
    else:
     item['external_processing_basis']=dict(license='CC-BY-4.0',primary_permission=permission,
       user_authorization='20261117 source-bound Codex data preparation',scope='original narrative and attribution; model qrels only; no train')
   if reason:excluded.append(dict(id=item['annotation_id'],reason=reason,query_id=item['query_id'],chunk_id=row['chunk_id']))
   else:prepared.append(item)
 finally:
  for db in dbs.values():db.close()
 refs=list({r['path']:r for r in refs}.values())
 for ref in refs:verify_binding(ROOT,ref)
 for name,items in [('sources.jsonl',prepared),('excluded.jsonl',excluded)]:
  with(out/name).open('w')as f:
   for item in items:f.write(json.dumps(item,ensure_ascii=False)+'\n')
 dump(out/'inputs.json',dict(inputs=refs,outputs=[binding(ROOT,out/'sources.jsonl'),binding(ROOT,out/'excluded.jsonl')],
      counts=dict(prepared=len(prepared),excluded=len(excluded),total=len(rows)),formal_R2_eligible=False))
 for stage in ('generation','review'):dump(out/f'{stage}.schema.json',schema())


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);p.add_argument('--model',default='gpt-6.1-sol');a=p.parse_args()
 if not re.fullmatch('[a-z0-9-]{3,90}',a.run_id):p.error('invalid run ID')
 out=ROOT/'data/processed/codex-retrieval-review'/a.run_id;out.mkdir(parents=True,exist_ok=True);(out/'receipts').mkdir(exist_ok=True)
 with lease(out/'worker.lock'):
  if not(out/'inputs.json').exists():prepare(out)
  inputs=json.loads((out/'inputs.json').read_text())
  for ref in inputs['inputs']+inputs['outputs']:verify_binding(ROOT,ref)
  rows=[json.loads(l)for l in (out/'sources.jsonl').open()];done={};path=out/'results.jsonl';attempt=0
  if path.exists():done={r['annotation_id']:r for r in map(json.loads,path.open())}
  for start in range(0,len(rows),24):
   batch=rows[start:start+24]
   if all(r['annotation_id']in done for r in batch):continue
   data=[dict(id=r['annotation_id'],query=r['query']['question'],text=r['record']['text'],attribution=r['record']['source_attribution'])for r in batch]
   packet=digest(data)[:24]
   while True:
    try:
     first=invoke_resolved(codex.invoke,ROOT,out,packet,'generate',data,a.model,'http://127.0.0.1:7890')
     second=invoke_resolved(codex.invoke,ROOT,out,packet,'review',data,a.model,'http://127.0.0.1:7890');break
    except RuntimeError as error:
     attempt+=1;archive_failed_attempts(out/'receipts')
     delay=recovery_delay(str(error),datetime.now(timezone.utc).isoformat(),datetime.now(timezone.utc),attempt)
     dump(out/'status.json',dict(status='retry_wait',reason=str(error),delay=delay,completed=len(done),target=len(rows)))
     for offset in range(0,delay,30):time.sleep(min(30,delay-offset))
   byid={r['id']:r for r in second['items']}
   for judgment in first['items']:
    rid=judgment['id'];item=next(r for r in batch if r['annotation_id']==rid)
    try:review=agreed_judgment(item['record']['text'],judgment,byid[rid])
    except ValueError as error:review=dict(relevance=None,agreement=False,reason=str(error),first=judgment,second=byid[rid],review_status='quarantine',formal_R2_eligible=False)
    done[rid]=dict(annotation_id=rid,query_id=item['query_id'],chunk_id=item['record']['chunk_id'],
       source_family=item['record']['source_family'],split=item['source_split'],packet=packet,review=review,input_sha256=digest(item))
   with(out/'results.jsonl.part').open('w')as f:
    for r in done.values():f.write(json.dumps(r,ensure_ascii=False)+'\n')
   (out/'results.jsonl.part').replace(path)
   dump(out/'status.json',dict(status='running',completed=len(done),target=len(rows),
      grades=Counter(str(r['review']['relevance'])for r in done.values()),formal_R2_eligible=False))
   print(json.dumps(dict(completed=len(done),target=len(rows))),flush=True)
  dump(out/'status.json',dict(status='source_queue_processed',completed=len(done),target=len(rows),formal_R2_eligible=False))
  with(out/'model-qrels.jsonl').open('w')as f:
   for r in done.values():
    if r['review']['relevance']is not None:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  dump(out/'report.json',dict(total_pool=inputs['counts']['total'],processed=len(done),excluded=inputs['counts']['excluded'],
       grades=Counter(str(r['review']['relevance'])for r in done.values()),formal_R2_queries=0,hit_at_5=None,
       limitation='source-permitted subset of an incomplete constructed pool; same-model blind calls, no independent gold or answerability/outside-pool audit'))
  dump(out/'manifest.json',dict(inputs=[binding(ROOT,out/'inputs.json')],outputs=[binding(ROOT,p)for p in sorted(out.rglob('*'))if p.is_file()and p.name not in('manifest.json','worker.lock')]))


if __name__=='__main__':main()
