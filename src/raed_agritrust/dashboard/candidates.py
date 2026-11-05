"""One frozen-scope browser for candidates, review material and engineering rows."""
import json, re
from .data import DashboardError
from .global_index import _active
from .context import display
from ..data_pipeline.contract import digest
from ..selection_view import View
from ..evidence_roles import RoleView
from ..topic_view import TopicView
from ..source_integrity import IntegrityView
from ..source_math import apply_mask
from ..topic_scope_mask import apply_candidate_mask

SCOPES = {'math_safe_candidate', 'math_review', 'agri_candidate', 'integrity_review', 'topic_review',
          'topic_scope_review', 'original_evidence', 'ordinary_qa', 'engineering'}


def open_view(root, scope, expected_run='', expected_view=''):
    if scope not in SCOPES:
        raise DashboardError('候选/复核范围无效。')
    active = _active(root)
    if active is None:
        raise DashboardError('当前冻结语料尚未就绪。')
    _, m, base = active
    if expected_run and expected_run != m['output_id']:
        raise DashboardError('语料版本已更新，请刷新。')
    refs = []
    for name in ([] if scope == 'engineering' else
                 ['active-evidence-roles.json'] if scope in ('original_evidence', 'ordinary_qa') else
                 ['active-evidence-roles.json', 'active-title-review.json'] if scope == 'topic_review' else
                 ['active-evidence-roles.json', 'active-title-review.json', 'active-source-integrity.json']):
        refs.append(json.loads((root / 'data/manifests' / name).read_text())['manifest'])
    if scope in ('math_safe_candidate', 'math_review'):
        refs.append(json.loads((root / 'data/manifests/active-source-math.json').read_text())['manifest'])
    topic_pointer = root / 'data/manifests' / 'active-topic-scope.json'
    if not topic_pointer.is_file():
        raise DashboardError('主题范围版本未发布，拒绝未掩码候选。')
    topic_ref = json.loads(topic_pointer.read_text())['manifest']
    revision = digest([m['selection_sha256'], scope, refs, topic_ref])
    if expected_view and expected_view != revision:
        raise DashboardError('候选/复核版本已更新，请刷新；保留旧记录引用。')
    if scope == 'engineering':
        view = View(root, m, base)
    elif scope in ('original_evidence', 'ordinary_qa'):
        view = RoleView(root, m, base, *refs, scope)
    elif scope == 'topic_review':
        view = TopicView(root, m, base, *refs, scope)
    elif scope == 'topic_scope_review':
        view = IntegrityView(root, m, base, *refs, 'agri_candidate')
    elif scope in ('math_safe_candidate', 'math_review'):
        view = IntegrityView(root, m, base, *refs[:3])
        try:
            apply_mask(view, refs[3], review=scope == 'math_review')
        except BaseException:
            view.close(); raise
    else:
        view = IntegrityView(root, m, base, *refs, scope)
    if scope != 'engineering':
        try:
            apply_candidate_mask(view, topic_ref, review=scope == 'topic_scope_review')
        except BaseException:
            view.close(); raise
    return view, revision


def records(root, scope='agri_candidate', query='', after=0, limit=10, expected_run='', expected_view=''):
    if type(after) is not int or not 0 <= after < 2**63 or type(limit) is not int or not 1 <= limit <= 20 or not isinstance(query, str) or len(query) > 120:
        raise DashboardError('候选分页或检索参数无效。')
    view, revision = open_view(root, scope, expected_run, expected_view)
    try:
        result = dict(status='ready', run_id=view.m['output_id'], scope=scope, scope_chunks=view.n,
                      view_sha256=revision, formal_R1=0,
                      message='候选或来源复核；不代表事实、安全、农业适用性或专家验收。')
        if query:
            result.update(query=query, results=view.search(query, 5))
        else:
            items, next_cursor = view.page(after, limit)
            result.update(items=items, cursor=after, next_cursor=next_cursor)
        return result
    finally:
        view.close()


def context(root, cid, scope='agri_candidate', offset=0, limit=12000, expected_run='', expected_view='', full=False):
    if not re.fullmatch('[0-9a-f]{64}', cid) or type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 20000:
        raise DashboardError('范围上下文参数无效。')
    view, revision = open_view(root, scope, expected_run, expected_view)
    try:
        result = display(view.context(cid), view.m['output_id'], cid, offset, limit, full)
    finally:
        view.close()
    result.update(evidence_scope=scope, view_sha256=revision,
                  scope_notice='只合并当前候选/复核范围允许的源跨度；缺口可因本范围隔离而产生，不代表原件丢失。完整归档须在来源审查入口单独查看。')
    return result
