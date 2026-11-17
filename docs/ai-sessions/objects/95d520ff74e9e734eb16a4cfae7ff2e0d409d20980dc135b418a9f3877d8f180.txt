"""Bind literal HSE dose rows to public source pages for held-out document review."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.source_bound_training import Plain

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);a=p.parse_args()
if not re.fullmatch('[a-z0-9-]{3,90}',a.run_id):p.error('invalid run ID')
table=ROOT/'data/processed/pesticide-tables/pesticide-tables-20261117-02'
base=ROOT/'data/processed/hse-notice-canonical/hse-notice-canonical-20261104-01'
policy=ROOT/'data/raw/external/hse/pesticide-evidence-20261104-01/copyright.html'
license_path=ROOT/'data/raw/external/govuk/global-uk-ogl-v3-evidence-20261028-01/ogl-v3.html'
def plain(path):
 parser=Plain();parser.feed(path.read_text());return ' '.join(' '.join(parser.parts).split()).lower()
if 're-use the crown material'not in plain(policy) or 'adapt the information'not in plain(license_path):
 raise ValueError('actual official reuse grant absent')
refs=[binding(ROOT,path)for path in (table/'manifest.json',table/'table-rows.jsonl',base/'pages.jsonl',
      base/'notice-page-relations.jsonl',policy,license_path,Path(__file__))]
for r in json.loads((table/'manifest.json').read_text())['inputs']:verify_binding(ROOT,r)
pages={r['page_id']:r for r in map(json.loads,(base/'pages.jsonl').open())}
relations={r['page_occurrence_id']:r for r in map(json.loads,(base/'notice-page-relations.jsonl').open())}
out=ROOT/'data/processed/pesticide-review-queue'/a.run_id;out.mkdir(parents=True,exist_ok=False)
counts=Counter();seen=set();source_refs={}
with (out/'records.jsonl').open('w') as good,(out/'quarantine.jsonl').open('w') as bad:
 for line in (table/'table-rows.jsonl').open():
  row=json.loads(line);page=pages[row['page_id']];text=page['content']['text']
  reason=None
  if re.search(r'confidential|all rights reserved|third.party copyright',text,re.I):reason='scope_exception_requires_review'
  for cell in row['transcription']['cell_spans']:
   if text[cell['start']:cell['end']]!=cell['quote']:raise ValueError('row evidence span differs')
  occurrences=[relations[s]for s in row['source_occurrences']]
  for relation in occurrences:
   for key in ('raw_file','pdf_file'):
    ref=relation[key]
    if ref['path']not in source_refs:verify_binding(ROOT,ref);source_refs[ref['path']]=ref
  key=digest([[(r['notice_key'],r['pdf_page'])for r in occurrences],row['transcription']['literal_columns']])
  if key in seen:reason='exact_duplicate_source_row'
  seen.add(key)
  item=dict(id=row['row_id'],text=text,selected_row=row['transcription'],split='test',
      source_family='hse-notice-'+occurrences[0]['notice_key'],source_occurrences=occurrences,
      attribution=dict(publisher='Health and Safety Executive',source_urls=[r['source_url']for r in occurrences],
         acknowledgement='Contains public sector information published by the Health and Safety Executive and licensed under the Open Government Licence',
         scope='Historical supplied statutory notice text and selected crop row only; current registration not established. No personal data, logos, images, confidential annex or third-party illustration submitted.'),
      processing_rights=dict(basis='published HSE Crown statutory table text; HSE copyright and OGL-v3 snapshots checked; per-page exception screen',
         external_model_review='approved_for_this_public_text_scope',train='no_heldout',redistribute='pending_final_scope_review'),
      review=None,formal_R4_qualified=False)
  item['input_sha256']=digest(item)
  if reason:bad.write(json.dumps(dict(record=item,reason=reason),ensure_ascii=False)+'\n');counts['quarantine']+=1
  else:good.write(json.dumps(item,ensure_ascii=False)+'\n');counts['review_inputs']+=1
for ref in refs:verify_binding(ROOT,ref)
refs.extend(source_refs.values())
dump(out/'report.json',dict(counts=counts,formal_R4_qualified=0,task='held-out historical document reading and safety-evidence review; no current-use recommendation'))
dump(out/'manifest.json',dict(version='hse-heldout-document-review-v1',inputs=refs,
     outputs=[binding(ROOT,p)for p in sorted(out.iterdir())]))
print(json.dumps(dict(counts=counts)))
