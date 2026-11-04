"""Wrap source fields/cues for the existing controlled double-review importer.

These items are source transcription review targets, not R4 questions/gold.
"""
import argparse,json,re,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest


def build(root,register_manifest,notice_manifest,run_id):
    root=Path(root).resolve();register_manifest=Path(register_manifest).resolve();notice_manifest=Path(notice_manifest).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid immutable review bundle')
    out=root/'data/processed/pesticide-source-review'/run_id
    if out.exists():raise FileExistsError('immutable source review package exists')
    refs=[binding(root,p)for p in(register_manifest,notice_manifest,Path(__file__))];sources=[]
    for path,kind in ((register_manifest,'register_field'),(notice_manifest,'notice_text_cue')):
        mf=json.loads(path.read_text())
        for ref in mf['inputs']+mf['outputs']:verify_binding(root,ref)
        ref=next(r for r in mf['outputs']if r['path'].endswith('/field-review.jsonl')or r['path'].endswith('/field-cue-review.jsonl'));refs.append(ref);sources.append((root/ref['path'],kind))
    out.mkdir(parents=True,exist_ok=False);counts=Counter();seen=set()
    with(out/'review-packet.jsonl').open('x',encoding='utf-8')as dest:
        for path,kind in sources:
            with path.open()as src:
                for line in src:
                    row=json.loads(line);source_id=row['target_id']if kind=='register_field'else row['canonical_cue_id'];iid='pesti-source-'+digest([kind,source_id])
                    if iid in seen:raise ValueError('duplicate source review target')
                    seen.add(iid);item=dict(item_id=iid,artifact_kind='source_field_transcription_review_not_r4_question',source_kind=kind,source_target=row,pesticide_safety=True,formal_R1=False,formal_R4=False,expert_review_status='none');packet=dict(item=item,item_sha256=digest(item),required_reviewers=2,review_status='pending_expert_review',proposed_action='Review literal transcription, table row/column/footnote/source binding and disclose unresolved applicability; does not approve current pesticide use or an R4 gold answer',reviews=[])
                    dest.write(json.dumps(packet,ensure_ascii=False,sort_keys=True)+'\n');counts[kind]+=1
    for ref in refs:verify_binding(root,ref)
    report=dict(schema_version='pesticide-source-double-review-v1',targets=len(seen),by_kind=dict(counts),required_independent_reviewers_per_target=2,real_reviewers_available=0,expert_reviewed=0,formal_R1=0,formal_R4=0,scope='Review source fields and literal cues only. No question, answerability, safety recommendation, qualified knowledge or R4 gold is created. Even source-review completion cannot grant these downstream qualifications.')
    dump(out/'report.json',report);dump(out/'manifest.json',dict(schema_version=report['schema_version'],inputs=refs,review_packet=binding(root,out/'review-packet.jsonl'),report=binding(root,out/'report.json'),formal_R4_eligible=False));print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--register-manifest',required=True);p.add_argument('--notice-manifest',required=True);p.add_argument('--run-id',required=True);a=p.parse_args();build(a.root,a.register_manifest,a.notice_manifest,a.run_id)
