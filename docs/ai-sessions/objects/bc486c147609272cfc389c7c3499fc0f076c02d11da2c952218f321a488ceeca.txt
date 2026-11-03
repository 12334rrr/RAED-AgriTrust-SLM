"""Current literal-source review counts, with explicitly provisional scopes."""
import json
from .global_index import _active
from .data import DashboardError
from ..selection_view import verify
from ..source_integrity import active_integrity_view,VERSION,SCOPES


def current(root,query='',scope='agri_candidate'):
    if scope not in SCOPES:raise DashboardError('原文质量复核范围无效。')
    active=_active(root)
    if active is None:return dict(status='not_ready',message='当前工程索引尚不可用。')
    pp=root/'data/manifests/active-source-integrity.json'
    if not pp.exists():return dict(status='not_ready',message='当前原文质量复核尚未激活。')
    ptr=json.loads(pp.read_text());im=json.loads(verify(root,ptr['manifest']).read_text());_,m,_=active;roles=json.loads((root/'data/manifests/active-evidence-roles.json').read_text());topics=json.loads((root/'data/manifests/active-title-review.json').read_text())
    if (im.get('schema_version')!=VERSION or im.get('active_snapshot')!=m['output_id']or im.get('corpus_sha256')!=m['corpus_sha256']or im.get('selection_sha256')!=m['selection_sha256']or im.get('role_manifest')!=roles['manifest']or im.get('topic_manifest')!=topics['manifest']):raise DashboardError('原文质量复核未绑定当前选择、来源与标题层。')
    report=json.loads(verify(root,next(r for r in im['outputs']if r['path'].endswith('/report.json'))).read_text())
    result=dict(status='ready',run_id=m['output_id'],counts=report['counts'],by_reason=report['by_reason'],additional_default_exclusions=report['additional_default_exclusions'],remaining_candidate_chunks=report['remaining_candidate_chunks'],formal_R1=0,expert_precision=None,expert_recall=None,message='纯声明/链接及维基两类数字表面串的可逆复核。未猜填数值，未命中不等于质量合格；不是农业事实或专家验收。')
    if query:
        view=active_integrity_view(root,scope)
        try:result.update(query=query,scope=scope,scope_chunks=view.n,results=view.search(query,5))
        finally:view.close()
    return result
