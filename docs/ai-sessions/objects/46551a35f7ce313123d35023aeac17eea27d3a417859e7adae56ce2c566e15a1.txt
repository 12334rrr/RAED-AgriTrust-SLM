"""Read snapshot-bound title-risk statistics and reversible candidate scopes."""
import json
from .global_index import _active
from .data import DashboardError
from ..selection_view import verify
from ..title_scope import VERSION
from ..topic_view import active_topic_view,SCOPES


def current(root,query='',scope='agri_candidate'):
    if scope not in SCOPES:raise DashboardError('标题复核范围无效。')
    active=_active(root)
    if active is None:return dict(status='not_ready',message='当前工程索引尚不可用。')
    pp=root/'data/manifests/active-title-review.json'
    if not pp.exists():return dict(status='not_ready',message='当前标题复核尚未激活。')
    ptr=json.loads(pp.read_text());tm=json.loads(verify(root,ptr['manifest']).read_text());_,m,_=active
    roles=json.loads((root/'data/manifests/active-evidence-roles.json').read_text())
    if tm.get('schema_version')!=VERSION or tm['active_snapshot']!=m['output_id'] or tm['corpus_sha256']!=m['corpus_sha256'] or tm['selection_sha256']!=m['selection_sha256'] or tm['role_manifest']!=roles['manifest']:
        raise DashboardError('标题复核未绑定当前来源与选择。')
    report=json.loads(verify(root,next(r for r in tm['outputs'] if r['path'].endswith('/report.json'))).read_text())
    result=dict(status='ready',run_id=m['output_id'],original_role_candidates=report['counts']['chunks'],provisionally_blocked_chunks=report['provisionally_blocked_chunks'],
                remaining_title_scope_candidates=report['remaining_title_scope_candidates'],by_status=report['by_status'],formal_R1=0,
                expert_precision=None,expert_recall=None,message='仅为标题字面风险复核，临时隔离可逆；保留混合农业/安全接口，未识别主题不等于无关。不是领域相关性验收。')
    if query:
        view=active_topic_view(root,scope)
        try:result.update(query=query,scope=scope,scope_chunks=view.n,results=view.search(query,5))
        finally:view.close()
    return result
