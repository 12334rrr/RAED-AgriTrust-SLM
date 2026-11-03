"""Recheck the active leaves' existing versioned ledgers, never inherit grants."""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust import sources
from raed_agritrust.data_completion import binding, dump
from raed_agritrust.data_pipeline.contract import file_hash


def resolve_ledger(root, reference):
    """Follow hash-bound modern and legacy consumption links, without guessing."""
    current=dict(path=reference['consumption_path'],sha256=reference['consumption_sha256'])
    trace=[];seen=set()
    for _ in range(20):
        cp=(root/current['path']).resolve()
        if not cp.is_relative_to(root) or str(cp) in seen:
            raise ValueError('unsafe or cyclic consumption reference')
        seen.add(str(cp))
        if file_hash(cp)!=current['sha256']:raise ValueError('consumption reference drift')
        trace.append(binding(root,cp));payload=json.loads(cp.read_text())
        explicit=payload.get('inputs',{}).get('v2_ledger')
        if explicit:
            lp=(root/explicit['path']).resolve()
            if not lp.is_relative_to(root) or file_hash(lp)!=explicit['sha256']:
                raise ValueError('explicit legacy ledger drift')
            return lp,trace
        lp=cp.parent/'sources.auto-verified.json'
        if lp.is_file():
            expected=payload.get('ledger_sha256')
            if expected and file_hash(lp)!=expected:raise ValueError('ledger drift')
            return lp,trace
        nxt=payload.get('input')
        if isinstance(nxt,dict) and 'consumption_path' in nxt:
            current=dict(path=nxt['consumption_path'],sha256=nxt['consumption_sha256'])
        else:
            nxt=payload.get('inputs',{}).get('consumption')
            if not nxt:return None,trace
            current=nxt
    raise ValueError('consumption chain depth exceeded')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True)
    args=p.parse_args();root=Path(args.root).resolve()
    import re
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',args.run_id):p.error('invalid run id')
    out=root/'data/processed/rights-review'/args.run_id;out.mkdir(parents=True,exist_ok=False)
    pointer=json.loads((root/'data/manifests/active-consolidated-index.json').read_text());mp=root/pointer['consumption_path']
    if file_hash(mp)!=pointer['consumption_sha256']:raise ValueError('active manifest drift')
    manifest=json.loads(mp.read_text());bindings=[binding(root,mp)];cohorts=[];summary=Counter();seen={}
    def audit_record(record):
        errors=[i.code for i in sources.validate_record(record) if i.severity=='error']
        for field,hashfield in (('audit_ref','audit_ref_sha256'),('research_evidence_ref','research_evidence_sha256')):
            rel=record.get(field);expected=record.get(hashfield)
            if not rel or not expected:errors.append('missing_'+field);continue
            path=(root/rel).resolve()
            if not path.is_relative_to(root) or not path.is_file() or file_hash(path)!=expected:errors.append('evidence_drift_'+field)
        result={}
        for purpose in sources.PURPOSES:
            denial=sources.gate(record,purpose)
            reasons=errors+([denial.code] if denial else [])
            result[purpose]=dict(eligible=not reasons,reason_codes=sorted(set(reasons)))
        return dict(source_id=record['source_id'],reviewer=record.get('reviewer'),reviewed_at=record.get('reviewed_at'),
                    review_due_at=record.get('review_due_at'),human_review_performed=record.get('human_review_performed'),
                    canonical_url=record.get('canonical_url'),permission_evidence_ref=record.get('permission_evidence_ref'),
                    obligations=record.get('obligations'),purposes=result)
    with (out/'source-purpose-decisions.jsonl').open('w') as f:
        for leaf in manifest['inputs']:
            found,paths=resolve_ledger(root,leaf)
            bindings.extend(paths)
            if found:
                ref=binding(root,found);bindings.append(ref)
                if str(found) not in seen:
                    totals=Counter()
                    for record in json.loads(found.read_text())['records']:
                        row=audit_record(record);row['ledger_path']=ref['path'];f.write(json.dumps(row,ensure_ascii=False)+'\n')
                        for purpose,decision in row['purposes'].items():totals[purpose+('=eligible' if decision['eligible'] else '=quarantine')]+=1
                    seen[str(found)]=dict(totals);summary.update(totals)
                cohorts.append(dict(cohort=leaf['run_id'],ledger=ref,source_counts=seen[str(found)]))
            else:cohorts.append(dict(cohort=leaf['run_id'],status='purpose_ledger_not_resolved',trace=paths))
    dump(out/'rights_report.json',dict(schema_version='active-purpose-ledger-recheck-v1',snapshot=pointer['run_id'],cohorts=cohorts,
                                      unique_ledger_count=len(seen),summary=dict(summary),
                                      limitation='Existing ledger replay, not a new grant. No chunk/source mapping or downstream qualification inferred. Unresolved leaves remain closed. Provider service authorization is separate.'))
    dump(out/'manifest.json',dict(inputs=bindings,outputs=[binding(root,out/'rights_report.json'),binding(root,out/'source-purpose-decisions.jsonl')]))
    print(json.dumps(dict(unique_ledgers=len(seen),resolved_cohorts=sum('ledger'in c for c in cohorts),summary=dict(summary))))
if __name__=='__main__':main()
