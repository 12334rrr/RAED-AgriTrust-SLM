"""Verify current source-review integrity; unreviewed readiness remains nonzero.

This checks a source packet, never whole-project R1-R4 qualified acceptance.
"""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import verify_binding
from raed_agritrust.pesticide_sources import current


def check(root,manifest):
    root=Path(root).resolve();m=json.loads(Path(manifest).read_text())
    if m.get('schema_version')!='pesticide-source-remediation-release-v1':raise ValueError('unknown source review release schema')
    refs=list(m['local_artifacts'])
    for ref in m['verification_manifests']:
        verify_binding(root,ref);child=json.loads((root/ref['path']).read_text());refs+=child.get('inputs',[])+child.get('outputs',[])
        for key in('report','review_packet','results'):
            if isinstance(child.get(key),dict):refs.append(child[key])
    unique={}
    for ref in refs:
        if ref['path']in unique and unique[ref['path']]!=ref:raise ValueError('conflicting source evidence bindings')
        unique[ref['path']]=ref;verify_binding(root,ref)
    delta=json.loads((root/m['raw_registry_delta']['path']).read_text());registry=json.loads((root/'data/manifests/dashboard-raw-extensions.json').read_text());entries={e['path']:e for e in registry['files']}
    if len(entries)!=len(registry['files']):raise ValueError('raw registry path collision')
    for entry in delta['added']:
        if entries.get(entry['path'])!=entry:raise ValueError('a frozen new raw registration changed or vanished')
        verify_binding(root,{k:entry[k]for k in('path','sha256','bytes','mtime_ns')})
    status=current(root)
    if status.get('status')!='ready':raise ValueError('source review packet unavailable')
    return dict(schema_version='pesticide-source-integrity-check-v1',integrity='passed',status='pending_source_and_domain_review',checked_files=len(unique),new_raw_entries_checked=len(delta['added']),source_status=status,formal_R1=0,formal_R4=0,whole_data_acceptance_granted=False,
                limitations=['Source transcription review is not R4 QA/gold or qualified R1. No Hit@5, grounding or confidence intervals measured here.','Current source dataset is unqualified: actual document scope/current use, field/table/footnote semantics, expert judgments and full qualified-release evidence still required.'])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',required=True);p.add_argument('--integrity-only',action='store_true',help='Zero exit for source integrity only, never for R1-R4 acceptance');a=p.parse_args()
    try:r=check(a.root,a.manifest);code=0 if a.integrity_only else 2
    except (ValueError,KeyError,OSError,StopIteration)as exc:r=dict(status='failed',error=str(exc));code=1
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(code)
