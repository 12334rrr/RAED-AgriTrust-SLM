"""Expose source-role counts and scoped candidate retrieval, not acceptance."""
import json
from .global_index import _active
from .data import DashboardError
from ..selection_view import verify
from ..evidence_roles import active_role_view,VERSION,SCOPES


def current(root,query='',scope='original_evidence'):
    if scope not in SCOPES:raise DashboardError('来源角色范围无效。')
    active=_active(root)
    if active is None:return dict(status='not_ready',message='当前工程索引尚不可用。')
    pointer=root/'data/manifests/active-evidence-roles.json'
    if not pointer.exists():return dict(status='not_ready',message='当前来源角色审查尚未激活。')
    link=json.loads(pointer.read_text());ref=link['manifest'];rm=json.loads(verify(root,ref).read_text());_,m,_=active
    if rm.get('schema_version')!=VERSION or rm['source_snapshot']!=m['output_id'] or rm['corpus_sha256']!=m['corpus_sha256'] or rm['selection_sha256']!=m['selection_sha256']:
        raise DashboardError('来源角色未绑定当前选择。')
    report=json.loads(verify(root,next(r for r in rm['outputs'] if r['path'].endswith('/report.json'))).read_text())
    if sum(v['chunks'] for v in report['by_role'].values())!=m['index_eligible_chunks']:raise DashboardError('来源角色数量与当前选择不符。')
    result=dict(status='ready',run_id=m['output_id'],engineering_chunks=m['index_eligible_chunks'],by_role=report['by_role'],
                r1_source_role_candidate_upper_bound=report['r1_source_role_candidate_upper_bound'],r1_minimum_gap_before_other_quality_losses=report['r1_minimum_gap_before_other_quality_losses'],
                formal_R1=0,message='原始证据角色只是候选上界；普通问答不充当原始权威证据。角色不等于质量、适用性或用途授权。')
    if query:
        view=active_role_view(root,scope)
        try:result.update(query=query,scope=scope,scope_chunks=view.n,results=view.search(query,5))
        finally:view.close()
    return result
