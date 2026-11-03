"""Verify the current unqualified annotation release; default readiness fails closed.

Integrity-only success is not R1-R4 acceptance. This version cannot grant a
formal release: its source members explicitly lack qualified quality evidence.
"""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import verify_binding
from raed_agritrust.dashboard.evaluation_candidates import current


def check(root,manifest):
    root=Path(root).resolve();manifest=Path(manifest).resolve();release=json.loads(manifest.read_text())
    if release.get('schema_version')!='retrieval-split-remediation-release-v1':raise ValueError('unsupported candidate release protocol')
    refs=list(release['local_artifacts'])
    for ref in release['verification_manifests']:
        verify_binding(root,ref);m=json.loads((root/ref['path']).read_text());refs.extend(m.get('inputs',[]));refs.extend(m.get('outputs',[]))
        for key in ('report','queries','results','items_file','source_bindings','review_packet'):
            if isinstance(m.get(key),dict):refs.append(m[key])
    unique={}
    for ref in refs:
        if ref['path']in unique and unique[ref['path']]!=ref:raise ValueError('conflicting frozen reference versions')
        unique[ref['path']]=ref;verify_binding(root,ref)
    status=current(root)
    if status.get('status')!='ready':raise ValueError('current annotation audit metadata unavailable')
    # No formal adapter is implied by candidate counts or a completed review.
    # Keep formal metrics unknown while original source quality is unqualified.
    return dict(schema_version='annotation-release-integrity-v1',integrity='passed',verified_files=len(unique),status='in_progress',formal_acceptance_granted=False,candidate_status=status,
                missing_evidence=['R1 qualified corpus and actual index membership proofs','R2 independent expert qrels, qualified evaluation source index and fixed measured Hit@5/CI','R3 approved source egress/budget, real generation, three filters and expert grounding/CI','R4 adequate independently reviewed questions, pesticide labels and safety scenario coverage'],
                limitation='Current candidate integrity/readiness verifier, not the future full qualified-release verifier. No null-to-gold conversion, no metrics from rank, no counting prior versions together.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',required=True);p.add_argument('--integrity-only',action='store_true',help='Exit zero for candidate integrity only; never grants formal acceptance');a=p.parse_args()
    try:r=check(a.root,a.manifest);code=0 if a.integrity_only else 2
    except (ValueError,KeyError,OSError,StopIteration)as e:r=dict(status='failed',error=str(e));code=1
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(code)
