"""Read explicitly activated, snapshot-bound diagnostic sidecars only."""
from functools import lru_cache
import json
from pathlib import Path
import re
from .data import DashboardError
from .global_index import _active
from ..auto_release.agris_metadata import local
from ..data_pipeline.contract import file_hash,text_hash
from ..selection_view import View


@lru_cache(maxsize=6)
def _read_rows(path,size,mtime,sha):
    p=Path(path)
    if file_hash(p)!=sha:raise DashboardError('诊断侧表哈希不符，拒绝展示。')
    rows={}
    with p.open(encoding='utf-8') as source:
        for line in source:
            r=json.loads(line);cid=r['chunk_id']
            if cid in rows:raise DashboardError('诊断侧表存在重复片段。')
            rows[cid]=r
    if (p.stat().st_size,p.stat().st_mtime_ns)!=(size,mtime):raise DashboardError('诊断侧表读取中变化。')
    return rows


def checked_json(root,ref):
    p=local(root,ref['path']);st=p.stat()
    if (st.st_size,st.st_mtime_ns)!=(ref['bytes'],ref['mtime_ns']) or file_hash(p)!=ref['sha256']:
        raise DashboardError('诊断清单已变化，拒绝展示。')
    return json.loads(p.read_text())


def rows_for(root,manifest,suffix):
    ref=next(r for r in manifest['outputs'] if r['path'].endswith(suffix))
    p=local(root,ref['path']);st=p.stat()
    if (st.st_size,st.st_mtime_ns)!=(ref['bytes'],ref['mtime_ns']):raise DashboardError('诊断侧表已变化，拒绝展示。')
    return _read_rows(str(p),st.st_size,st.st_mtime_ns,ref['sha256'])


def detail(root,cid,expected_run=''):
    root=Path(root).resolve()
    if not re.fullmatch('[0-9a-f]{64}',cid):raise DashboardError('诊断片段ID无效。')
    active=_active(root)
    if active is None:raise DashboardError('活动语料尚不可用。')
    ref,m,base=active
    if expected_run and expected_run!=ref['run_id']:raise DashboardError('语料已更新，请刷新诊断。')
    pp=root/'data/manifests/active-data-quality-review.json'
    if not pp.is_file():return dict(status='not_ready',message='尚未激活本版数据诊断。')
    ptr=json.loads(pp.read_text())
    if ptr.get('schema_version')!='active-data-quality-review-v1' or ptr['active_snapshot']!=ref['run_id'] or ptr['corpus_sha256']!=m['corpus_sha256']:
        raise DashboardError('诊断未绑定当前知识快照。')
    lang=checked_json(root,ptr['language_manifest']);fields=checked_json(root,ptr['fields_manifest'])
    if fields.get('active_snapshot')!=ref['run_id'] or fields.get('corpus_sha256')!=m['corpus_sha256'] or ptr['language_manifest'] not in fields['inputs']:
        raise DashboardError('字段层与语言依据不一致。')
    language=rows_for(root,lang,'field-language-review.jsonl').get(cid)
    scoped=rows_for(root,fields,'fields.jsonl').get(cid)
    # Exact selected membership and current text checked even for a pending/absent review.
    view=View(root,m,base)
    try:chunk=view.get(cid)
    except ValueError as e:raise DashboardError('该片段不属于当前活动选择。') from e
    finally:view.close()
    if language is None and scoped is None:return dict(status='not_reviewed',run_id=ref['run_id'],message='本条不在已复核语言问题清单；不代表质量已通过。',formal_R1=0)
    if language is None or scoped is None or language['text_sha256']!=text_hash(chunk['text']) or scoped['text_sha256']!=text_hash(chunk['text']) or scoped['doc_version']!=chunk['doc_version']:
        raise DashboardError('诊断与当前原文版本不一致。')
    return dict(status='ready',run_id=ref['run_id'],review_run=ptr['review_run'],chunk_id=cid,language=language,scoped_fields=scoped,
                formal_R1=0,message='自动词表仅记录提及；不证明主体、推荐地区、生效时间或农艺适用性。专项诊断不代表正式质量验收。')
