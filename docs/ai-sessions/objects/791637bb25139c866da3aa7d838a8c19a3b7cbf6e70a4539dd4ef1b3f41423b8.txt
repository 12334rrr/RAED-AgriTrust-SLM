"""Serve the complete available indexed parent context, with visible gaps."""
from functools import lru_cache
import json
import re
import sqlite3
import zlib

from .data import DashboardError
from .global_index import _active as active_global
from ..auto_release.agris_metadata import local
from ..data_pipeline.contract import file_hash
from ..data_pipeline.contract import text_hash
from ..selection_view import VERSION as VIEW_VERSION,View


@lru_cache(maxsize=8)
def checked(path,size,mtime,sha):
    if file_hash(path)!=sha:raise DashboardError('上下文文件与冻结哈希不符。')
    return True


def page(root,cid,offset=0,limit=12000,expected_run='',full=False):
    if not re.fullmatch('[0-9a-f]{64}',cid)or type(offset)is not int or offset<0 or type(limit)is not int or not 1<=limit<=20000:raise DashboardError('上下文参数无效。')
    active=active_global(root)
    if active is None:return dict(status='not_ready',message='统一语料尚未就绪。')
    ref,m,base=active
    if expected_run and expected_run!=ref['run_id']:raise DashboardError('统一语料已更新，请刷新后查看上下文。')
    if m.get('schema_version')==VIEW_VERSION:
        try:
            view=View(root,m,base)
            try:row=view.context(cid)
            finally:view.close()
        except ValueError as error:raise DashboardError('当前选择视图无法读取该片段；它可能已隔离、不存在或版本校验失败。')from error
        return display(row,ref['run_id'],cid,offset,limit,full)
    pointer=root/'data/manifests/active-corpus-context.json'
    if not pointer.exists():return dict(status='not_ready',message='本版全库上下文正在生成，当前片段正文仍可查看。')
    link=json.loads(pointer.read_text())
    if link['run_id']!=ref['run_id']:return dict(status='not_ready',message='新版本的上下文正在核对，请稍后刷新。')
    mp=local(root,link['consumption_path'])
    if file_hash(mp)!=link['consumption_sha256']:raise DashboardError('上下文清单变化。')
    cm=json.loads(mp.read_text())
    if (cm.get('schema_version')!='indexed-parent-context-release-v1'or cm.get('status')!='ready'
            or cm['corpus_sha256']!=m['corpus_sha256']or cm['lookup_sha256']!=m['lookup_sha256']
            or cm['consumption_sha256']!=ref['consumption_sha256']or cm['chunks']!=m['index_eligible_chunks']
            or cm.get('full_actual_chunk_id_coverage')is not True):raise DashboardError('上下文未绑定当前全部索引。')
    path=local(root,cm['database_path'])
    if not path.is_relative_to(root/'data/processed/context-release'):raise DashboardError('上下文位置无效。')
    for p,sha in [(path,cm['database_sha256']),(base/'lookup.sqlite',m['lookup_sha256'])]:
        st=p.stat();checked(p,st.st_size,st.st_mtime_ns,sha)
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)as db:
        found=db.execute('SELECT c.payload FROM members m JOIN contexts c ON c.id=m.context_id WHERE m.cid=?',(cid,)).fetchone()
    if found is None:raise DashboardError('当前索引不存在该片段上下文。')
    inflater=zlib.decompressobj();raw=inflater.decompress(found[0],64*1024*1024+1)
    if len(raw)>64*1024*1024 or not inflater.eof:raise DashboardError('上下文超过冻结大小上限。')
    row=json.loads(raw)
    if cid not in row['chunk_ids']:raise DashboardError('上下文与片段ID不符。')
    return display(row,ref['run_id'],cid,offset,limit,full)


def display(row,run_id,cid,offset,limit,full=False):
    if full:return dict(status='ready',run_id=run_id,context=row)
    display=[];cursor=0
    for s in row['segments']:
        if s['start']>cursor:display.append(f"\n\n[未入库原文区间 {cursor}–{s['start']}，此处保留缺口]\n\n")
        display.append(s['text']);cursor=s['end']
    if row['parent_chars']is not None and row['parent_chars']>cursor:display.append(f"\n\n[原文尾部 {cursor}–{row['parent_chars']} 未入库]\n")
    elif not row['source_complete']and row['parent_chars']is None:display.append('\n\n[本页仅含已入库区间，源文尾部完整性尚未证明]\n')
    text=''.join(display)
    if offset>len(text):raise DashboardError('上下文游标超出范围。')
    return dict(status='ready',run_id=run_id,chunk_id=cid,source_complete=row['source_complete'],
                source_id=row['source_id'],source_hash=row['source_hash'],source_attribution=row['source_attribution'],
                license=row['license'],license_scope=row['license_scope'],covered_chars=row['covered_chars'],
                source_spans=[[s['start'],s['end']]for s in row['segments']],contributing_chunks=len(row['chunk_ids']),
                text=text[offset:offset+limit],offset=offset,total=len(text),next_offset=offset+limit if offset+limit<len(text)else None,
                coordinate_system='context_display_unicode_characters_including_explicit_gap_markers',scope=row['scope'])


def archived_parent(root,cid,offset=0,limit=12000,expected_run=''):
    """Inspect the frozen full parent separately from approved index coverage."""
    if not re.fullmatch('[0-9a-f]{64}',cid)or type(offset)is not int or offset<0 or type(limit)is not int or not 1<=limit<=20000:raise DashboardError('归档父记录参数无效。')
    active=active_global(root)
    if active is None:raise DashboardError('当前语料暂不可用。')
    ref,m,base=active
    if expected_run and expected_run!=ref['run_id']:raise DashboardError('语料版本已更新，请刷新。')
    def unpack(blob):
        inflater=zlib.decompressobj();raw=inflater.decompress(blob,64*1024*1024+1)
        if len(raw)>64*1024*1024 or not inflater.eof:raise DashboardError('归档记录超过大小上限。')
        return json.loads(raw)
    if m.get('schema_version')==VIEW_VERSION:
        try:
            view=View(root,m,base)
            try:chunk=view.get(cid)
            finally:view.close()
        except ValueError as error:raise DashboardError('当前选择视图无法读取该片段；它可能已隔离、不存在或版本校验失败。')from error
    else:
        lookup=base/'lookup.sqlite';s=lookup.stat();checked(lookup,s.st_size,s.st_mtime_ns,m['lookup_sha256'])
        with sqlite3.connect(lookup.as_uri()+'?mode=ro',uri=True)as db:
            found=db.execute('SELECT payload FROM chunks WHERE id=?',(cid,)).fetchone()
        if found is None:raise DashboardError('当前索引不存在该片段。')
        chunk=unpack(found[0])
    cohort=next((item for item in m['inputs']if item['run_id']==chunk['consolidation_source_run']),None)
    if cohort is None:raise DashboardError('归档来源批次不符。')
    parent_ref=None
    for _ in range(5):
        path=local(root,cohort['consumption_path'])
        if file_hash(path)!=cohort['consumption_sha256']:raise DashboardError('归档来源清单变化。')
        leaf=json.loads(path.read_text())
        if leaf.get('source_parent_database'):parent_ref=leaf['source_parent_database'];break
        if leaf.get('input_database_sha256')and re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',leaf.get('base_run','')):
            parent_ref=dict(path=f"data/quarantine/full-unification/{leaf['base_run']}/state.sqlite",sha256=leaf['input_database_sha256']);break
        if cohort.get('normalized_database'):parent_ref=cohort['normalized_database'];break
        if not isinstance(leaf.get('input'),dict)or 'consumption_sha256'not in leaf['input']:break
        cohort=leaf['input']
    if parent_ref is None:return dict(status='not_ready',message='该批次尚无可自动核验的完整父记录映射；当前入库上下文仍可查看。')
    path=local(root,parent_ref['path'])
    if not path.is_relative_to(root/'data/quarantine/full-unification'):raise DashboardError('归档父记录位置无效。')
    s=path.stat();checked(path,s.st_size,s.st_mtime_ns,parent_ref['sha256'])
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)as db:
        found=db.execute('SELECT payload FROM records WHERE rid=?',(chunk['record_id'],)).fetchone()
    if found is None:raise DashboardError('归档父记录不存在。')
    parent=unpack(found[0]);text=parent['content']['text']
    if (parent['record_id']!=chunk['record_id']or parent['source_hash']!=chunk['source_hash']or parent['doc_id']!=chunk['doc_id']
            or text_hash(text)!=chunk['doc_version']or text[chunk['char_start']:chunk['char_end']]!=chunk['text']):raise DashboardError('归档全文与当前片段版本或位置不符。')
    if offset>len(text):raise DashboardError('归档父记录游标超出范围。')
    return dict(status='ready',run_id=ref['run_id'],chunk_id=cid,title=parent['content']['title'],text=text[offset:offset+limit],
                offset=offset,total=len(text),next_offset=offset+limit if offset+limit<len(text)else None,
                parent_text_sha256=chunk['doc_version'],source_hash=chunk['source_hash'],record_id=chunk['record_id'],
                archive_coverage_complete=True,upstream_completeness='not_verified',
                parent_quality_state=parent['quality']['terminal_state'],coordinate_system='normalized_parent_text_unicode_characters',
                scope='全部归档父记录字符；这不证明上游摘要或论文完整。可能包含尚未获准入库的区间，仅供来源审查，不扩大咨询、训练或外发许可。')
