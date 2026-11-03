"""Frozen candidate audit metadata, separate from expert gold and metrics."""
import json
from pathlib import Path
from .global_index import _active
from ..data_completion import verify_binding


def _read(root,ref):
    verify_binding(root,ref)
    return json.loads((root/ref['path']).read_text())


def _report(root,manifest):
    ref=manifest.get('report')or next(r for r in manifest['outputs']if r['path'].endswith('/report.json'))
    return _read(root,ref)


def current(root):
    root=Path(root).resolve();active=_active(root)
    if active is None:return dict(status='not_ready',message='当前工程快照尚不可用。')
    paths=[root/'data/manifests'/n for n in ('active-retrieval-annotation.json','active-r4-candidates.json','active-evaluation-reservations.json')]
    if not all(p.exists()for p in paths):return dict(status='not_ready',message='评测候选审核包尚未发布。')
    rp,ep,fp=[json.loads(p.read_text())for p in paths]
    pool=_read(root,rp['pool_manifest']);r4=_read(root,ep['manifest']);scope=_read(root,pool['source_manifest'])
    if scope['active_snapshot']!=active[0]['run_id']or r4['corpus_binding']['index_run_id']!=active[0]['run_id']or scope['selection_sha256']!=active[1]['selection_sha256']:raise ValueError('candidate audit refers to another engineering snapshot')
    for name,key in [('active-evidence-roles.json','role_manifest'),('active-title-review.json','topic_manifest'),('active-source-integrity.json','integrity_manifest')]:
        if scope[key]!=json.loads((root/'data/manifests'/name).read_text())['manifest']:raise ValueError('candidate source masks changed')
    pa=_report(root,_read(root,rp['audit_manifest']));ea=_report(root,_read(root,ep['audit_manifest']))
    if pa['status']!='passed'or ea['status']!='source_binding_checks_passed':raise ValueError('candidate source audit did not pass')
    pr=_report(root,_read(root,rp['review_manifest']));er=_read(root,ep['review_manifest']);families=_read(root,fp['manifest']);sr=_report(root,scope)
    literal=_report(root,_read(root,ep['construction_manifest']))
    if literal['flagged']or literal['input_candidates']!=r4['counts']['total']:raise ValueError('active candidate construction findings unresolved')
    return dict(status='ready',run_id=active[0]['run_id'],scope='frozen_annotation_audit_metadata_not_acceptance',
                R2=dict(dev_queries=pa['query_splits']['dev'],test_query_candidates=pa['query_splits']['test'],relationships=pa['relationships_checked'],reviewed_queries=pr['reviewed_queries'],formal_queries=0,hit_at_5=None,confidence_interval=None),
                R4=dict(candidates=r4['counts']['total'],dimensions=r4['counts']['dimensions_present'],pesticide_candidates=r4['counts']['pesticide_subset'],pesticide_minimum_gap=ea['pesticide_minimum_gap'],expert_reviewed=er['reviewed'],formal=0,prior_split_quarantined=sr['r4_split_proposals']['quarantine_source_split_mismatch']),
                reserved_families=families['family_count'],message='只展示冻结候选审计。构造问题不是农户实录；相关性、可答性与独立性待真实复核。农药候选均为研究背景缺条件拒答，不能证明登记剂量能力；正式R1–R4均未完成。')
