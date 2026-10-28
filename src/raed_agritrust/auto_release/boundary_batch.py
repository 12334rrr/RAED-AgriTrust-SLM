"""Stream approved AGRIS leaf cohorts through versioned boundary conservation."""
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import sqlite3

from ..acquisition import lease
from ..data_pipeline.contract import file_hash,text_hash,digest
from ..data_pipeline.inventory import atomic_json,now
from ..data_pipeline.store import Store
from .agris_metadata import local
from .approved_boundaries import resegment,audit_group,VERSION
from .index_v2 import build_sharded_index,ShardedBM25Index


def release(root,config_path,output_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not config_path.is_relative_to(root)or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,90}',output_id):raise ValueError('invalid private repair config/id')
    cfg=json.loads(config_path.read_text())
    if cfg['schema_version']!='approved-boundary-batch-config-v1':raise ValueError('invalid boundary batch schema')
    work=root/'data/interim'/output_id;dest=root/'data/processed/acquisition-release'/output_id
    manifest=root/'data/manifests'/output_id/'consumption.json';report=local(root,cfg['audit_path'])
    with lease(work/'_worker.lock'):
        if dest.exists()or manifest.exists()or report.exists():raise FileExistsError('immutable boundary batch exists')
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:raise OSError('boundary batch disk reserve')
        ref=cfg['input'];source=local(root,ref['path']);mp=local(root,ref['consumption_path']);gp=local(root,cfg['grouping']['path']);pp=local(root,cfg['parents']['path'])
        bindings={source:ref['sha256'],mp:ref['consumption_sha256'],gp:cfg['grouping']['sha256'],pp:cfg['parents']['sha256'],config_path:file_hash(config_path),Path(__file__):file_hash(Path(__file__)),Path(__file__).with_name('approved_boundaries.py'):file_hash(Path(__file__).with_name('approved_boundaries.py')),Path(__file__).with_name('abstract_boundaries.py'):file_hash(Path(__file__).with_name('abstract_boundaries.py'))}
        for p,sha in bindings.items():
            if file_hash(p)!=sha:raise ValueError('frozen boundary input changed: '+str(p.relative_to(root)))
        old=json.loads(mp.read_text())
        if old['output_id']!=ref['run_id']or old['corpus_sha256']!=ref['sha256']or old.get('indexed_id_coverage')!=1.0:raise ValueError('incomplete approved input cohort')
        groups=sqlite3.connect(gp.as_uri()+'?mode=ro',uri=True);groups.execute('PRAGMA query_only=ON')
        parents=sqlite3.connect(pp.as_uri()+'?mode=ro',uri=True);parents.execute('PRAGMA query_only=ON')
        staging=work/'_release';staging.mkdir();corpus=staging/'knowledge_corpus.jsonl'
        lookup=sqlite3.connect(staging/'lookup.sqlite');lookup.execute('CREATE TABLE chunks(id TEXT PRIMARY KEY,payload BLOB NOT NULL)')
        seen_agris=set();copied=set();counts=Counter();removed=Counter();new_ids=set();source_files={}
        def write(out,row):
            if row['chunk_id']in new_ids:raise ValueError('duplicate revised leaf ID')
            new_ids.add(row['chunk_id']);out.write(json.dumps(row,ensure_ascii=False)+'\n');lookup.execute('INSERT INTO chunks VALUES(?,?)',(row['chunk_id'],Store.pack(row)))
        with corpus.open('w',encoding='utf-8')as out,(staging/'boundary_decisions.jsonl').open('w',encoding='utf-8')as decisions:
            # Copy other approved source types byte-for-field, outside repair.
            with source.open()as handle:
                for line in handle:
                    row=json.loads(line);counts['input_chunks']+=1
                    if row.get('upstream_locator',{}).get('type')=='agris':seen_agris.add(row['chunk_id'])
                    else:write(out,row);copied.add(digest(row));counts['unchanged_non_agris_chunks']+=1
            grouped_ids=set()
            with source.open('rb')as handle:
                for rid,ver,sha in groups.execute('SELECT DISTINCT rid,version,sha FROM spans WHERE cohort=? ORDER BY rid,version,sha',(ref['run_id'],)):
                    original=[]
                    for offset,size,cid in groups.execute('SELECT offset,bytes,cid FROM spans WHERE cohort=? AND rid=? AND version=? AND sha=? ORDER BY start',(ref['run_id'],rid,ver,sha)):
                        handle.seek(offset);row=json.loads(handle.read(size))
                        if (row['record_id'],row['doc_version'],row['source_hash'],row['chunk_id'])!=(rid,ver,sha,cid):raise ValueError('grouping pointer mismatch')
                        grouped_ids.add(cid);original.append(row)
                    found=parents.execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()
                    if found is None:raise ValueError('full frozen source parent missing')
                    parent=Store.unpack(found[0]);text=parent['content']['text']
                    if parent['source_hash']!=sha or parent['doc_id']!=original[0]['doc_id']or text_hash(text)!=ver:raise ValueError('source parent identity/version mismatch')
                    revised,decision=resegment(original,text)
                    # A separate conservation verifier checks every character,
                    # metadata field, new ID, boundary and quarantine reason.
                    audit_group(original,revised,text,decision)
                    for row in revised:write(out,row)
                    decisions.write(json.dumps(decision,ensure_ascii=False)+'\n')
                    counts['agris_parents_checked']+=1;counts['revised_agris_chunks']+=len(revised)
                    counts['complete_approved_parents']+=int(decision['complete_approved_parent'])
                    counts['partially_approved_parents']+=int(not decision['complete_approved_parent'])
                    counts['fully_quarantined_parents']+=int(not revised)
                    for span in decision['removed_spans']:removed[span['reason']]+=span['end']-span['start']
                    loc=original[0]['upstream_locator'];source_files[loc['path']]=sha
                    if counts['agris_parents_checked']%5000==0:
                        lookup.commit();atomic_json(work/'_status.json',dict(at=now(),status='source_conservation',counts=dict(counts)));print(dict(counts),flush=True)
            if grouped_ids!=seen_agris:raise ValueError('full original AGRIS grouping coverage mismatch')
        groups.close();parents.close();lookup.commit();lookup.close()
        if counts['input_chunks']!=old['index_eligible_chunks']:raise ValueError('input leaf count changed')
        # Independently compare all untouched records with the frozen input.
        actual_copied=set();actual_ids=set()
        with sqlite3.connect((staging/'lookup.sqlite').resolve().as_uri()+'?mode=ro',uri=True)as db,corpus.open()as handle:
            for line in handle:
                row=json.loads(line);cid=row['chunk_id']
                if cid in actual_ids or Store.unpack(db.execute('SELECT payload FROM chunks WHERE id=?',(cid,)).fetchone()[0])!=row:raise ValueError('lookup/corpus payload mismatch')
                actual_ids.add(cid)
                if row.get('upstream_locator',{}).get('type')!='agris':actual_copied.add(digest(row))
        if actual_copied!=copied or actual_ids!=new_ids:raise ValueError('unchanged source record set changed')
        corpus_sha=file_hash(corpus)
        build_sharded_index(corpus,staging/'index',n_shards=cfg['index_shards'],corpus_sha256=corpus_sha)
        index=ShardedBM25Index(staging/'index')
        try:
            if {cid for db in index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')}!=new_ids:raise ValueError('boundary index ID coverage mismatch')
        finally:index.close()
        audit=dict(schema_version='approved-boundary-conservation-audit-v1',at=now(),status='passed',run_id=output_id,
                   counts=dict(counts),removed_character_reasons=dict(removed),input_corpus_sha256=ref['sha256'],corpus_sha256=corpus_sha,
                   full_original_agris_input_coverage=True,all_approved_characters_accounted_for=True,no_new_source_characters=True,
                   inherited_rights_source_and_frozen_splits_preserved=True,unchanged_other_source_rows_compared=True,
                   actual_index_lookup_and_corpus_payloads_reconciled=True,source_parent_database_sha256=cfg['parents']['sha256'],
                   formal_R1=0,scope='Full frozen-parent/approved-character conservation; prior source-reference audits remain applicable. No new source purpose, factual or semantic acceptance.')
        for p,sha in bindings.items():
            if file_hash(p)!=sha:raise ValueError('boundary input/code changed during release')
        atomic_json(report,audit)
        result=dict(schema_version='acquisition-index-release-v2',at=now(),status='partial_ready',output_id=output_id,
                    base_run=ref['run_id'],supersedes=[ref['run_id']],input=ref,boundary_version=VERSION,
                    index_eligible_chunks=len(new_ids),indexed_id_coverage=1.0,counts=dict(counts),removed_character_reasons=dict(removed),
                    corpus_sha256=corpus_sha,lookup_sha256=file_hash(staging/'lookup.sqlite'),config_sha256=bindings[config_path],
                    boundary_reference_audit_path=cfg['audit_path'],boundary_reference_audit_sha256=file_hash(report),
                    source_parent_database=cfg['parents'],formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,
                    scope='Approved source sentence boundary repair; unsupported edges/oversize material remain in recorded quarantine, original snapshots retained. No new rights or formal knowledge acceptance.')
        atomic_json(staging/'consumption.json',result);dest.parent.mkdir(parents=True,exist_ok=True);staging.rename(dest);atomic_json(manifest,result)
        atomic_json(work/'_status.json',dict(at=now(),status='completed',counts=dict(counts),chunks=len(new_ids)))
        return result
