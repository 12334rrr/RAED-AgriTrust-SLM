"""Bounded, version-bound inspection of parsed Wikipedia candidates."""
from functools import lru_cache
from contextlib import closing
import json
import re
import sqlite3
import zlib

from .data import DashboardError
from ..auto_release.agris_metadata import local
from ..data_pipeline.contract import file_hash
from ..data_pipeline.contract import text_hash
from ..data_pipeline.reading_units import units, VERSION as READING_VERSION


@lru_cache(maxsize=8)
def _verified(path,size,mtime,expected):
    if file_hash(path)!=expected:raise DashboardError('维基解析数据库哈希不符。')
    return True


def _active(root):
    pointer=root/'data/manifests/active-wiki-parsed.json'
    if not pointer.exists():return None
    ref=json.loads(pointer.read_text());mp=local(root,ref['consumption_path']);ap=local(root,ref['audit_path'])
    if file_hash(mp)!=ref['consumption_sha256']or file_hash(ap)!=ref['audit_sha256']:raise DashboardError('维基解析清单已变化。')
    m=json.loads(mp.read_text());audit=json.loads(ap.read_text())
    if m['schema_version']!='wiki-structured-parse-release-v1'or m['run_id']!=ref['run_id']or audit.get('status')!='passed'or audit.get('database_sha256')!=m['database_sha256']:raise DashboardError('维基解析尚未通过完整性核对。')
    path=local(root,m['database_path']);s=path.stat();_verified(path,s.st_size,s.st_mtime_ns,m['database_sha256'])
    return ref,m,path


def overview(root):
    active=_active(root)
    if active is None:return dict(status='not_ready',message='维基结构化解析正在处理。')
    ref,m,_=active
    return dict(status='ready',run_id=ref['run_id'],counts=m['counts'],issues=m['issue_record_counts'],
                at=m['at'],formal_R1=0,index_eligible_chunks=0,message='全部已选择农业候选的解析视图；保留未展开结构，未知用途继续隔离。')


def page(root,after=0,limit=10,language='',q='',expected_run=''):
    if type(after)is not int or not 0<=after<2**63 or type(limit)is not int or not 1<=limit<=20 or language not in ('','zh','en')or len(q)>120:raise DashboardError('维基分页参数无效。')
    active=_active(root)
    if active is None:return dict(status='not_ready',items=[],next_cursor=None)
    ref,m,path=active
    if expected_run and expected_run!=ref['run_id']:raise DashboardError('维基解析版本已更新，请刷新。')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True))as db:
        rows=db.execute('SELECT rowid,id,language,title,source_chars,parsed_chars,templates,tables,state FROM records WHERE rowid>? AND(?="" OR language=?)AND(?="" OR instr(lower(title),lower(?))>0) ORDER BY rowid LIMIT ?',(after,language,language,q,q,limit+1)).fetchall()
        total=db.execute('SELECT count(*)FROM records WHERE(?="" OR language=?)AND(?="" OR instr(lower(title),lower(?))>0)',(language,language,q,q)).fetchone()[0]
    keys=['ordinal','record_id','language','title','source_chars','parsed_chars','templates','tables','state']
    items=[dict(zip(keys,row))for row in rows[:limit]]
    return dict(status='ready',run_id=ref['run_id'],items=items,total=total,cursor=after,next_cursor=items[-1]['ordinal']if len(rows)>limit else None,formal_R1=0)


def detail(root,record_id,view='parsed',offset=0,limit=12000,expected_run=''):
    if not re.fullmatch('[0-9a-f]{64}',record_id)or view not in ('parsed','source','sentences','tables','templates','references','json')or type(offset)is not int or offset<0 or type(limit)is not int or not 1<=limit<=20000:raise DashboardError('维基详情参数无效。')
    active=_active(root)
    if active is None:raise DashboardError('维基解析暂不可用。')
    ref,_,path=active
    if expected_run and expected_run!=ref['run_id']:raise DashboardError('维基解析版本已更新，请刷新。')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True))as db:
        found=db.execute('SELECT payload FROM records WHERE id=?',(record_id,)).fetchone()
    if found is None:raise DashboardError('维基条目不存在。')
    inflater=zlib.decompressobj();raw=inflater.decompress(found[0],64*1024*1024+1)
    if len(raw)>64*1024*1024 or not inflater.eof:raise DashboardError('维基条目超过已冻结解析大小上限。')
    row=json.loads(raw)
    if row['record_id']!=record_id:raise DashboardError('维基条目身份不符。')
    if view=='json':return dict(run_id=ref['run_id'],record=row,scope='Complete parsed candidate JSON, not an approved consultation record.')
    content=(list(units(row['parsed']['text'])) if view=='sentences' else
             row['parsed']['text']if view=='parsed'else row['source_text']if view=='source'else row['parsed'][view])
    if offset>len(content):raise DashboardError('维基详情游标超出范围。')
    size=limit if isinstance(content,str)else min(limit,50 if view=='sentences'else 10)
    return dict(status='ready',run_id=ref['run_id'],record_id=record_id,title=row['title'],language=row['language'],view=view,
                offset=offset,total=len(content),content=content[offset:offset+size],next_offset=offset+size if offset+size<len(content)else None,
                coordinate_system='unicode_characters'if isinstance(content,str)else'array_items',
                attribution=row['source_attribution'],source_hash=row['source_hash'],parent_doc_version=row['parent_doc_version'],
                source_node_coverage=row['parsed']['source_node_coverage'],templates=row['parsed']['unresolved_template_count'],
                tables=len(row['parsed']['tables']),references=len(row['parsed']['references']),state=row['state'],
                reading_version=READING_VERSION if view=='sentences' else None,
                parsed_text_sha256=text_hash(row['parsed']['text']),
                span_coordinate_system='frozen_parsed_text_unicode_characters' if view=='sentences' else None,
                reading_scope='按标点/段落展示全部解析字符；边界为启发式，末段不证明上游句子完整，数量不计知识片段。' if view=='sentences' else None,
                scope='解析候选审查；模板/表格等未决项显式保留，原有用途许可不因解析而改变。')
