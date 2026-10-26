"""Consolidate frozen, licensed local indexes without counting their union twice.

Exact cross-split or frozen-family conflicts quarantine the entire group.
No source grant, training set or independent evaluation is manufactured here.
"""
from pathlib import Path
from collections import Counter
from functools import lru_cache
from types import SimpleNamespace
import json
import re
import shutil
import sqlite3
import unicodedata

from ..acquisition import lease
from ..data_pipeline.contract import file_hash,digest,normalize,text_hash,validate_chunk
from ..data_pipeline.inventory import atomic_json,now
from ..data_pipeline.pipeline import final_record
from ..data_pipeline.store import Store
from .agris_metadata import local
from .index_v2 import build_sharded_index,ShardedBM25Index


def text_key(text,mode='legacy-normalize-v1'):
    if mode=='legacy-normalize-v1':return digest(normalize(text))
    if mode=='nfc-all-whitespace-v2':return digest(' '.join(unicodedata.normalize('NFC',text).split()))
    raise ValueError('unsupported consolidation text key')


def register(db,row,cohort,ordinal,key_mode='legacy-normalize-v1'):
    for key in ('chunk_id','doc_id','record_id','source_id','source_hash','source_family','split_group_id','upstream_locator','char_start','char_end','text_sha256'):
        if not row.get(key) and row.get(key)!=0:raise ValueError('incomplete consolidation provenance: '+key)
    if row['split'] not in ('train','dev','test') or text_hash(row['text'])!=row['text_sha256']:
        raise ValueError('invalid consolidation text hash/split')
    key=text_key(row['text'],key_mode);cid=row['chunk_id']
    old=db.execute('SELECT text_key,text_sha FROM ids WHERE id=?',(cid,)).fetchone()
    if old and (old[0]!=key or old[1]!=row['text_sha256']):raise ValueError('one chunk ID identifies different text')
    db.execute('INSERT OR IGNORE INTO ids VALUES (?,?,?)',(cid,key,row['text_sha256']))
    db.execute('INSERT OR IGNORE INTO texts VALUES (?,?,?,?,?,?)',(key,cid,row['split'],0,cohort,Store.pack(row)))
    db.execute('UPDATE texts SET conflict=1 WHERE key=? AND split!=?',(key,row['split']))
    for kind,value in [('family',row['source_family']),('group',row['split_group_id'])]:
        db.execute('INSERT OR IGNORE INTO splits VALUES (?,?,?,0)',(kind,value,row['split']))
        db.execute('UPDATE splits SET conflict=1 WHERE kind=? AND id=? AND split!=?',(kind,value,row['split']))
    db.execute('INSERT INTO members VALUES (?,?,?,?,?,?,?)',(key,cid,row['source_family'],row['split_group_id'],row['split'],cohort,ordinal))


def selection_database(path):
    db=sqlite3.connect(path);db.execute('PRAGMA journal_mode=OFF');db.execute('PRAGMA synchronous=OFF');db.executescript('CREATE TABLE ids(id TEXT PRIMARY KEY,text_key TEXT,text_sha TEXT);CREATE TABLE texts(key TEXT PRIMARY KEY,id TEXT,split TEXT,conflict INTEGER,cohort TEXT,payload BLOB);CREATE TABLE splits(kind TEXT,id TEXT,split TEXT,conflict INTEGER,PRIMARY KEY(kind,id));CREATE TABLE members(key TEXT,id TEXT,family TEXT,groupid TEXT,split TEXT,cohort TEXT,ordinal INTEGER);CREATE INDEX member_key ON members(key);')
    return db


def selected(db):
    return db.execute('''SELECT t.key,t.id,t.cohort,t.payload FROM texts t WHERE t.conflict=0 AND NOT EXISTS (
      SELECT 1 FROM members m JOIN splits s ON (s.kind='family' AND s.id=m.family) OR (s.kind='group' AND s.id=m.groupid)
      WHERE m.key=t.key AND s.conflict=1) ORDER BY t.rowid''')


def close_conflicts(db):
    """Propagate a conflicting exact key through its complete frozen families."""
    db.execute('CREATE INDEX IF NOT EXISTS member_family ON members(family)')
    db.execute('CREATE INDEX IF NOT EXISTS member_group ON members(groupid)')
    while True:
        before=db.total_changes
        db.execute('''UPDATE splits SET conflict=1 WHERE conflict=0 AND (
          (kind='family' AND id IN (SELECT m.family FROM members m JOIN texts t ON t.key=m.key WHERE t.conflict=1)) OR
          (kind='group' AND id IN (SELECT m.groupid FROM members m JOIN texts t ON t.key=m.key WHERE t.conflict=1)))''')
        db.execute('''UPDATE texts SET conflict=1 WHERE conflict=0 AND key IN (
          SELECT m.key FROM members m JOIN splits s ON (s.kind='family' AND s.id=m.family)
          OR (s.kind='group' AND s.id=m.groupid) WHERE s.conflict=1)''')
        if db.total_changes==before:break


def release(root,config_path,output_id):
    root=Path(root).resolve();cfg=json.loads(config_path.read_text())
    if cfg['schema_version']!='consolidated-index-config-v1' or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',output_id):raise ValueError('invalid consolidated config/id')
    key_mode=cfg.get('dedup_text_key','legacy-normalize-v1');text_key('',key_mode)
    whole_family=cfg.get('conflict_closure','legacy-direct-v1')
    if whole_family not in ('legacy-direct-v1','whole-frozen-family-v2'):raise ValueError('unsupported conflict closure')
    directory=root/'data/interim'/output_id;destination=root/'data/processed/acquisition-release'/output_id;manifests=root/'data/manifests'/output_id
    with lease(directory/'_worker.lock'):
        if destination.exists() or manifests.exists():raise FileExistsError('immutable consolidated release exists')
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:raise OSError('consolidation disk reserve')
        module_sha=file_hash(Path(__file__));config_sha=file_hash(config_path);inputs=cfg['inputs'];names={r['run_id'] for r in inputs}
        if len(names)!=len(inputs):raise ValueError('duplicate input cohort')
        for ref in inputs:
            if file_hash(local(root,ref['consumption_path']))!=ref['consumption_sha256']:raise ValueError('input consumption changed')
            data=json.loads(local(root,ref['consumption_path']).read_text())
            if (data.get('schema_version') not in ('acquisition-index-release-v1','acquisition-index-release-v2','agris-metadata-index-release-v1')
                    or data['output_id']!=ref['run_id'] or data['corpus_sha256']!=ref['sha256'] or data.get('indexed_id_coverage')!=1.0
                    or names.intersection(data.get('supersedes',[]))):raise ValueError('unverified or superseded input cohort')
        selection=selection_database(directory/'_selection.sqlite');source_files={};input_rows=0;enriched=0;by_cohort=Counter()
        for ref in inputs:
            path=local(root,ref['path'])
            if file_hash(path)!=ref['sha256']:raise ValueError('input corpus changed')
            normalized=None
            if ref.get('normalized_database'):
                dbref=ref['normalized_database'];dbpath=local(root,dbref['path'])
                if file_hash(dbpath)!=dbref['sha256']:raise ValueError('provenance database changed')
                normalized=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True);normalized.execute('PRAGMA query_only=ON')
            with path.open() as handle:
                for ordinal,line in enumerate(handle):
                    row=json.loads(line)
                    if not row.get('source_hash') or not row.get('upstream_locator'):
                        if normalized is None:raise ValueError('missing provenance requires frozen original database')
                        found=normalized.execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()
                        if not found:raise ValueError('missing normalized parent')
                        parent=final_record(SimpleNamespace(db=normalized),Store.unpack(found[0]));validate_chunk(row,parent)
                        locator=parent['upstream_locator'];raw=local(root,locator['path']);sha=parent['source_hash']
                        if locator['path'] not in source_files:
                            if file_hash(raw)!=sha:raise ValueError('original source drift during enrichment')
                            source_files[locator['path']]=sha
                        row.update(source_hash=sha,upstream_locator=locator,consolidation_provenance_restored=True);enriched+=1
                    register(selection,row,ref['run_id'],ordinal,key_mode);input_rows+=1;by_cohort[ref['run_id']]+=1
                    if input_rows%100000==0:selection.commit();print('registered',input_rows,flush=True)
            if file_hash(path)!=ref['sha256']:raise ValueError('input changed during scan')
            if normalized:
                normalized.close()
                if file_hash(local(root,ref['normalized_database']['path']))!=ref['normalized_database']['sha256']:raise ValueError('provenance database changed during scan')
        initial_conflicts=selection.execute('SELECT COUNT(*) FROM texts WHERE conflict=1').fetchone()[0]
        if whole_family=='whole-frozen-family-v2':close_conflicts(selection)
        selection.commit();staging=directory/'_release';staging.mkdir();corpus=staging/'knowledge_corpus.jsonl';lookup=sqlite3.connect(staging/'lookup.sqlite');lookup.execute('CREATE TABLE chunks(id TEXT PRIMARY KEY,payload BLOB NOT NULL)');accepted=set();retained=Counter()
        with corpus.open('w') as out,(staging/'duplicate_links.jsonl').open('w') as aliases:
            for key,cid,cohort,payload in selected(selection):
                row=Store.unpack(payload);row['consolidation_source_run']=cohort
                out.write(json.dumps(row,ensure_ascii=False)+'\n');lookup.execute('INSERT INTO chunks VALUES (?,?)',(cid,Store.pack(row)));accepted.add(cid);retained[cohort]+=1
                for mid,mcohort,ordinal in selection.execute('SELECT id,cohort,ordinal FROM members WHERE key=?',(key,)):
                    if mid!=cid or mcohort!=cohort:aliases.write(json.dumps(dict(canonical_chunk_id=cid,member_chunk_id=mid,source_run=mcohort,source_ordinal=ordinal))+'\n')
        lookup.commit();lookup.close();total_unique=selection.execute('SELECT COUNT(*) FROM texts').fetchone()[0];conflicts=selection.execute('SELECT COUNT(*) FROM texts WHERE conflict=1').fetchone()[0];family_conflicts=selection.execute("SELECT COUNT(*) FROM splits WHERE kind='family' AND conflict=1").fetchone()[0];group_conflicts=selection.execute("SELECT COUNT(*) FROM splits WHERE kind='group' AND conflict=1").fetchone()[0];selection.close()
        result=dict(schema_version='consolidated-index-release-v1',at=now(),status='partial_ready',output_id=output_id,index_role='consolidated_view',input_cohorts=sorted(names),cohort_count=len(names),inputs=inputs,input_rows=input_rows,unique_exact_texts_before_conflict_filter=total_unique,exact_duplicate_rows=input_rows-total_unique,index_eligible_chunks=len(accepted),index_quarantined_unique_texts=total_unique-len(accepted),exact_cross_split_groups=conflicts,source_family_split_conflicts=family_conflicts,source_group_split_conflicts=group_conflicts,retained_by_cohort=dict(retained),input_rows_by_cohort=dict(by_cohort),provenance_enriched_rows=enriched,source_files_checked=source_files,corpus_sha256=file_hash(corpus),lookup_sha256=file_hash(staging/'lookup.sqlite'),config_sha256=config_sha,release_module_sha256=module_sha,formal_R1=0,formal_R3=0,formal_R4=0,distillation_generated=0,train=0,semantic_duplicate_recall='not_measured',expert_calibration='not_measured',scope='Local union of frozen purpose-approved engineering corpora; exact/family conflicts quarantined; not independent factual calibration or formal R1 acceptance.')
        result.update(dedup_text_key=key_mode,conflict_closure=whole_family,initial_cross_split_text_keys=initial_conflicts)
        build_sharded_index(corpus,staging/'index',n_shards=cfg['index_shards'],cache_mib=256,corpus_sha256=result['corpus_sha256']);index=ShardedBM25Index(staging/'index')
        try:
            actual={cid for conn in index._connections() for cid, in conn.execute('SELECT chunk_id FROM docs')}
            if actual!=accepted:raise ValueError('actual global index differs from accepted set')
            result['indexed_id_coverage']=1.0;result['loader_smoke_hits']=[dict(chunk_id=h.chunk_id,score=h.score) for h in index.search('wheat irrigation soil yield',top_k=5)]
        finally:index.close()
        if file_hash(Path(__file__))!=module_sha or file_hash(config_path)!=config_sha:raise ValueError('implementation/config changed during consolidation')
        for ref in inputs:
            if file_hash(local(root,ref['path']))!=ref['sha256']:raise ValueError('input corpus changed before publication')
            if file_hash(local(root,ref['consumption_path']))!=ref['consumption_sha256']:raise ValueError('input consumption changed before publication')
        for path,sha in source_files.items():
            if file_hash(local(root,path))!=sha:raise ValueError('enriched source changed before publication')
        atomic_json(staging/'consumption.json',result);destination.parent.mkdir(parents=True,exist_ok=True);staging.rename(destination);manifests.mkdir(parents=True);atomic_json(manifests/'consumption.json',result);return result


def query(root,run_id,text,top_k=5):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid consolidated run')
    directory=root/'data/processed/acquisition-release'/run_id;m=json.loads((directory/'consumption.json').read_text())
    if m['schema_version']!='consolidated-index-release-v1':raise ValueError('not a consolidated index')
    if file_hash(directory/'lookup.sqlite')!=m['lookup_sha256']:raise ValueError('global lookup changed')
    index=ShardedBM25Index(directory/'index')
    try:
        if index.manifest['corpus_sha256']!=m['corpus_sha256']:raise ValueError('global index binding changed')
        with sqlite3.connect((directory/'lookup.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            hits=[]
            for hit in index.search(text,top_k=top_k):
                row=Store.unpack(db.execute('SELECT payload FROM chunks WHERE id=?',(hit.chunk_id,)).fetchone()[0]);hits.append(dict(chunk_id=hit.chunk_id,score=hit.score,record=row))
        return dict(run_id=run_id,query=text,results=hits,independent_retrieval_quality='not_measured')
    finally:index.close()
