"""Read the explicitly activated consolidated local index."""
import json
import sqlite3
from .data import DashboardError, unpack
from ..data_pipeline.contract import file_hash
from ..auto_release.agris_metadata import local
from ..auto_release.consolidated import query
from ..selection_view import VERSION as VIEW_VERSION,View


def _active(root):
    pointer=root/'data/manifests/active-consolidated-index.json'
    if not pointer.exists():return None
    ref=json.loads(pointer.read_text());manifest=local(root,ref['consumption_path'])
    if file_hash(manifest)!=ref['consumption_sha256']:raise ValueError('active consolidated manifest changed')
    data=json.loads(manifest.read_text())
    if data['schema_version']not in ('consolidated-index-release-v1',VIEW_VERSION) or data['output_id']!=ref['run_id']:raise ValueError('invalid current index selection')
    directory=root/'data/processed/acquisition-release'/ref['run_id']
    if file_hash(directory/'consumption.json')!=ref['consumption_sha256']:raise ValueError('published consolidated manifest changed')
    if data.get('indexed_id_coverage')!=1.0:raise ValueError('active corpus is not completely indexed')
    return ref,data,directory


def _summary(active):
    ref,data,_=active
    return dict(status='ready',run_id=ref['run_id'],chunks=data['index_eligible_chunks'],cohort_count=data['cohort_count'],
                at=data.get('at'),cohorts=data.get('retained_by_cohort',{}),corpus_sha256=data['corpus_sha256'],
                formal_R1=0,message='工程语料检索；独立事实质量和命中率尚未验收。')


def current(root,text=''):
    active=_active(root)
    if active is None:return {'status':'not_ready','message':'统一索引正在构建和核验。'}
    result=_summary(active);ref,_,_=active
    if active[1]['schema_version']==VIEW_VERSION:
        view=View(root,active[1],active[2])
        try:
            if text:result.update(query=text,results=view.search(text,5),independent_retrieval_quality='not_measured')
        finally:view.close()
    elif text:result.update(query(root,ref['run_id'],text,5))
    return result


def records_page(root,after=0,limit=10,expected_run=''):
    """Keyset browse the actual activated lookup; never scan candidate corpora."""
    if type(after)is not int or not 0<=after<2**63 or type(limit)is not int or not 1<=limit<=20:
        raise DashboardError('统一语料分页参数无效；每页支持1–20条。')
    active=_active(root)
    if active is None:return dict(status='not_ready',items=[],next_cursor=None,message='统一索引正在构建和核验。')
    if expected_run and expected_run!=active[0]['run_id']:raise DashboardError('统一语料版本已更新，请刷新后重新浏览。')
    _,manifest,directory=active
    if manifest['schema_version']==VIEW_VERSION:
        view=View(root,manifest,directory)
        try:items,next_cursor=view.page(after,limit)
        finally:view.close()
        return dict(**_summary(active),items=items,cursor=after,next_cursor=next_cursor,
            scope='Frozen selected index membership, backed by actual physical BM25 documents and byte-addressed source corpus rows. Contextual values inherit unvalidated parent metadata; null has an explicit reason. Not formal qualification.')
    path=directory/'lookup.sqlite'
    if file_hash(path)!=manifest['lookup_sha256']:raise ValueError('active lookup changed')
    before=path.stat()
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)as db:
        db.execute('PRAGMA query_only=ON')
        rows=db.execute('SELECT rowid,id,payload FROM chunks WHERE rowid>? ORDER BY rowid LIMIT ?',(after,limit+1)).fetchall()
    items=[]
    for ordinal,cid,payload in rows[:limit]:
        row=unpack(payload)
        if row.get('chunk_id')!=cid:raise ValueError('lookup identity mismatch')
        items.append(dict(ordinal=ordinal,chunk_id=cid,record=row))
    if(path.stat().st_size,path.stat().st_mtime_ns)!=(before.st_size,before.st_mtime_ns):raise ValueError('lookup changed during page read')
    return dict(**_summary(active),items=items,cursor=after,next_cursor=items[-1]['ordinal']if len(rows)>limit else None,
                scope='Activated engineering corpus only; source and frozen-split fields preserved. Not a training grant or formal R1 acceptance.')
