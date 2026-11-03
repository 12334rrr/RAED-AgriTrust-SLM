"""Freeze limited literal candidate findings without granting expert quality."""
import argparse,json,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust import r4_construction as guards
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest


def run(root,release,output):
    root=Path(root).resolve();release=Path(release).resolve();out=Path(output).resolve()
    m=json.loads((release/'manifest.json').read_text());refs=[binding(root,p)for p in (release/'manifest.json',release/'items.jsonl',Path(__file__),Path(guards.__file__))]
    rows=[json.loads(s)for s in (release/'items.jsonl').read_text().splitlines()]
    if digest(rows)!=m['items_sha256']:raise ValueError('candidate release logical hash differs')
    for ref in refs+m['inputs']:verify_binding(root,ref)
    out.mkdir(parents=True,exist_ok=False);findings=Counter();flagged=0;kept=0;pest=0
    with (out/'dispositions.jsonl').open('x',encoding='utf-8')as f:
        for item in rows:
            reasons=guards.item_findings(item);findings.update(reasons)
            if reasons:flagged+=1
            else:kept+=1;pest+=bool(item.get('pesticide_safety'))
            f.write(json.dumps(dict(item_id=item['item_id'],item_sha256=digest(item),action='quarantine_literal_construction'if reasons else'candidate_pending_semantic_and_expert_review',reasons=reasons,expert_review_status='none',formal_R4=False),sort_keys=True)+'\n')
    report=dict(schema_version=guards.VERSION,status='literal_construction_checked',input_candidates=len(rows),flagged=flagged,by_reason=dict(findings),unflagged_candidates=kept,unflagged_pesticide_candidates=pest,formal_R4=0,limitation='Limited function-word and placeholder checks only; unflagged is not a known entity, relevant agricultural fact, approved pesticide label or expert gold. Counts across versions must not be summed.')
    dump(out/'report.json',report);dump(out/'manifest.json',dict(schema_version=guards.VERSION,inputs=refs,report=binding(root,out/'report.json'),dispositions=binding(root,out/'dispositions.jsonl'),formal_R4_eligible=False));print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--release',required=True);p.add_argument('--output',required=True);a=p.parse_args();run(a.root,a.release,a.output)
