"""Re-extract only the exact source-supported language scopes; keep frozen v1."""
import argparse,json
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.selection_view import View,verify
from raed_agritrust.scoped_fields import annotate_scopes,VERSION
import raed_agritrust.scoped_fields as scoped_module


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True);p.add_argument('--language-release',required=True,type=Path)
 a=p.parse_args();root=Path(a.root).resolve()
 import re
 if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',a.run_id):p.error('invalid run id')
 out=root/'data/processed/scoped-fields'/a.run_id;out.mkdir(parents=True,exist_ok=False)
 lm=json.loads((a.language_release/'manifest.json').read_text());ref=next(r for r in lm['outputs'] if r['path'].endswith('field-language-review.jsonl'))
 verify_binding(root,ref);refs=[binding(root,a.language_release/'manifest.json'),ref,binding(root,Path(__file__)),binding(root,Path(scoped_module.__file__))]
 pp=root/'data/manifests/active-consolidated-index.json';pointer=json.loads(pp.read_text());mp=verify(root,dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256']))
 refs.extend([binding(root,pp),binding(root,mp)]);m=json.loads(mp.read_text());v=View(root,m,root/'data/processed/acquisition-release'/pointer['run_id'])
 counts=Counter();old_unsupported=Counter();seen=set();target=out/'fields.jsonl'
 try:
  with (root/ref['path']).open() as src,target.open('w') as f:
   for line in src:
    review=json.loads(line);row=v.get(review['chunk_id']);result=annotate_scopes(row,review)
    if row['chunk_id'] in seen:raise ValueError('duplicate reviewed member')
    seen.add(row['chunk_id']);counts['rows']+=1;counts[result['status']]+=1
    for field in ('crop','region','growth_stage','applicable_conditions'):
     hit=any(s['fields'][field]['values'] for s in result['scopes']);counts[field+'_mention']+=hit
     if not review['old_vocabulary_supported']:old_unsupported[field+'_mention']+=hit
    counts['rejected_matches']+=sum(len(s['rejected_matches']) for s in result['scopes'])
    result['language_review_status']=review['status'];f.write(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n')
 finally:v.close()
 for r in refs:verify_binding(root,r)
 report=dict(schema_version=VERSION,counts=dict(counts),previously_unsupported_mentions=dict(old_unsupported),formal_R1=0,
             language_population=len(seen),corpus_sha256=m['corpus_sha256'],active_snapshot=pointer['run_id'],
             limitation='Re-extracted affected scopes only; not all million rows, expert quality or applicability. Frozen original field layer unchanged.')
 dump(out/'report.json',report);dump(out/'manifest.json',dict(schema_version=VERSION,active_snapshot=pointer['run_id'],corpus_sha256=m['corpus_sha256'],inputs=refs,outputs=[binding(root,target),binding(root,out/'report.json')]))
 print(json.dumps(report))
if __name__=='__main__':main()
