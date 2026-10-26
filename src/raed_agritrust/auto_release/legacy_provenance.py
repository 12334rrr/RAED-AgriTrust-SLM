"""Restore a legacy retrieval projection using its frozen full chunk/record evidence.

This is a new local index, not a new grant or an R1 qualification. The old
release and training/evaluation artifacts remain immutable.
"""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import re
import shutil
import sqlite3
from types import SimpleNamespace

from ..acquisition import lease
from ..data_pipeline.contract import file_hash, digest, normalize, validate_chunk, row_hash
from ..data_pipeline.inventory import atomic_json, now
from ..data_pipeline.pipeline import final_record
from ..data_pipeline.store import Store
from .agris_metadata import local, frozen_corpora
from .ledger_v2 import AutoLedger
from .protocol import purpose_decision_v2, quality_v2_codes_for_text, high_risk_text
from .index_v2 import build_sharded_index, ShardedBM25Index


def restored_row(projection, chunk, parent, sid, permission, source):
    """Join only an identical chunk, span and frozen parent identity."""
    if row_hash(projection) != projection['row_sha256']:
        raise ValueError('legacy retrieval row hash changed')
    if row_hash(chunk) != chunk['row_sha256']:
        raise ValueError('legacy full chunk row hash changed')
    for key in ('chunk_id', 'doc_id', 'text', 'split', 'position', 'title_path', 'source_id'):
        if projection.get(key) != chunk.get(key):
            raise ValueError('legacy retrieval/full-chunk disagreement: ' + key)
    if chunk['record_id'] != parent['record_id'] or chunk['source_family'] != parent['source_family']:
        raise ValueError('legacy parent identity disagreement')
    validate_chunk(chunk, parent)
    if not sid or source is None or source['source_id'] != sid:
        raise ValueError('no evidence-backed effective source mapping')
    result = {k:v for k,v in chunk.items() if k not in ('row_sha256', 'auto_v2')}
    result.update(source_id=sid, baseline_source_id=chunk.get('source_id'),
        source_hash=parent['source_hash'], original_text_hash=parent['original_text_hash'],
        original_text_ref=parent['original_text_ref'], upstream_locator=parent['upstream_locator'],
        rights_decision_ref=permission['decision_ref'], source_rights_refs=permission['ledger_ref'],
        license_family=source.get('license_family'), license_version=source.get('license_version'),
        source_attribution={k:source.get(k) for k in ('title','publisher','canonical_url','obligations','audit_ref')},
        origin_record_type=parent['record_type'], origin_dataset=parent['upstream_locator']['dataset'],
        review_basis=['structured_rule_checked','exact_span_checked','frozen_source_mapping_checked'],
        evidence_level='legacy_qa_or_document_uncalibrated', human_review_performed=False)
    return result


def release(root, output_id, config_path):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',output_id):raise ValueError('invalid output ID')
    cfg=json.loads(config_path.read_text())
    if cfg['schema_version']!='legacy-provenance-release-v1':raise ValueError('unsupported config')
    interim=root/'data/interim'/output_id
    with lease(interim/'_worker.lock'):
        references={k:dict(v) for k,v in cfg['inputs'].items()}
        for ref in references.values():
            if file_hash(local(root,ref['path']))!=ref['sha256']:raise ValueError('frozen input changed: '+ref['path'])
        implementation_sha=file_hash(Path(__file__));config_sha=file_hash(config_path)
        manifests=root/'data/manifests'/output_id;destination=root/'data/processed/acquisition-release'/output_id
        if destination.exists() or manifests.exists():raise FileExistsError('immutable output exists')
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:raise OSError('disk reserve')
        baseline=json.loads(local(root,references['release_manifest']['path']).read_text())
        if baseline['baseline']['baseline_run']!=cfg['base_run']:raise ValueError('wrong baseline snapshot')
        for role,rel in [('full_corpus','corpus/chunks.jsonl'),('retrieval','retrieval/retrieval-corpus.jsonl')]:
            if baseline['files'][rel]['sha256']!=references[role]['sha256']:raise ValueError('legacy manifest mismatch')
        ledger=AutoLedger(root,cfg['baseline_ledgers'],references['researched_ledger']['path'],references['v2_ledger']['path'])
        texts,families,baselines=frozen_corpora(root,cfg['baseline_corpora'])
        if any(cfg['supersedes'] in Path(r['path']).parts for r in baselines):raise ValueError('old cohort duplicated in baselines')
        staging=interim/'_release';staging.mkdir();corpus=staging/'knowledge_corpus.jsonl'
        db_path=local(root,references['database']['path']);sidecar=local(root,references['eligibility']['path'])
        raw_files={};ids=set();prior_ids=set();reasons=Counter();by_source=Counter();by_dataset=Counter();denied=0
        with sqlite3.connect(db_path.as_uri()+'?mode=ro',uri=True) as db,sqlite3.connect(sidecar.as_uri()+'?mode=ro',uri=True) as elig:
            db.execute('PRAGMA query_only=ON');elig.execute('PRAGMA query_only=ON');store=SimpleNamespace(db=db)
            if not json.loads(dict(db.execute('SELECT key,value FROM meta')).get('report_done','false')):raise ValueError('incomplete normalized snapshot')
            @lru_cache(maxsize=256)
            def parent(rid):
                found=db.execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()
                if not found:raise ValueError('legacy record missing')
                return final_record(store,Store.unpack(found[0]))
            with local(root,references['retrieval']['path']).open() as old,local(root,references['full_corpus']['path']).open() as full,corpus.open('w') as out,(staging/'purpose_decisions.jsonl').open('w') as decisions:
                from itertools import zip_longest
                for a,b in zip_longest(old,full):
                    if a is None or b is None:raise ValueError('legacy projection/full-corpus row conservation failed')
                    projection=json.loads(a);chunk=json.loads(b);row=parent(chunk['record_id']);prior_ids.add(projection['chunk_id'])
                    hit=elig.execute('SELECT dataset,sid,ok FROM e WHERE rid=?',(chunk['record_id'],)).fetchone()
                    if not hit or hit[2][1]!='1':raise ValueError('old accepted chunk has no matching index qualification')
                    dataset,sid,_=hit;permission=ledger.decisions([sid] if sid else []);source=ledger.effective_record(sid) if sid else None
                    restored=restored_row(projection,chunk,row,sid,permission,source)
                    raw_path=local(root,row['upstream_locator']['path'])
                    if str(raw_path) not in raw_files:
                        actual=file_hash(raw_path)
                        if actual!=row['source_hash']:raise ValueError('original source version changed')
                        raw_files[str(raw_path)]=actual
                    elif raw_files[str(raw_path)]!=row['source_hash']:raise ValueError('one original path has conflicting source versions')
                    extra=quality_v2_codes_for_text(chunk['text'])
                    if high_risk_text(chunk['text']) or re.search(cfg['additional_risk_pattern'],row['content']['text'],re.I):extra.append('application_or_pesticide_conditions_not_approved')
                    if dataset!=row['upstream_locator']['dataset']:extra.append('effective_mapping_dataset_disagreement')
                    key=digest(normalize(chunk['text']))
                    if key in texts:extra.append('exact_text_in_frozen_or_current_corpus')
                    splits=families.get(row['source_family'],set())
                    if splits and splits!={row['split']}:extra.append('frozen_family_split_conflict')
                    verdict=purpose_decision_v2(rights_purposes=permission['purposes'],state=row['quality']['terminal_state'],benchmark=row['metadata']['benchmark_group'],risk=int(row['quality']['rule_signals']['high_risk']),split=row['split'],quality_extra=extra)
                    decisions.write(json.dumps(dict(chunk_id=chunk['chunk_id'],source_id=sid,index=verdict['index'],rights_decision_ref=permission['decision_ref']))+'\n')
                    if not verdict['index']['eligible']:
                        denied+=1;reasons.update(verdict['index']['reason_codes']);continue
                    if chunk['chunk_id'] in ids:raise ValueError('duplicate accepted identity')
                    ids.add(chunk['chunk_id']);texts.add(key);families.setdefault(row['source_family'],set()).add(row['split']);by_source[sid]+=1;by_dataset[dataset]+=1
                    out.write(json.dumps(restored,ensure_ascii=False)+'\n')
            result=dict(schema_version='acquisition-index-release-v2',at=now(),base_run=cfg['base_run'],output_id=output_id,status='partial_ready' if ids else 'no_usable_data',
                scope='Legacy QA/document provenance restored and locally indexed; no independent factual calibration, new training grant or teacher generation.',
                supersedes=[cfg['supersedes']],prior_corpus_sha256=references['retrieval']['sha256'],retained_vs_prior=len(ids&prior_ids),newly_indexed_vs_prior=len(ids-prior_ids),removed_vs_prior=len(prior_ids-ids),
                index_eligible_chunks=len(ids),index_quarantined_chunks=denied,quarantine_reason_counts=dict(reasons),by_source=dict(by_source),by_dataset=dict(by_dataset),
                original_files_checked=len(raw_files),original_files_digest=digest(raw_files),baseline_corpora=baselines,inputs=references,config_sha256=config_sha,release_module_sha256=implementation_sha,
                corpus_sha256=file_hash(corpus),formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,expert_calibration='not_measured',near_duplicate_recall='not_measured')
            if ids:
                build_sharded_index(corpus,staging/'index',n_shards=cfg['index_shards'],corpus_sha256=result['corpus_sha256']);index=ShardedBM25Index(staging/'index')
                try:
                    actual={cid for conn in index._connections() for cid, in conn.execute('SELECT chunk_id FROM docs')}
                    if actual!=ids:raise ValueError('actual index ID mismatch')
                    result['indexed_id_coverage']=1.0;result['loader_smoke_hits']=[dict(chunk_id=h.chunk_id,score=h.score) for h in index.search('小麦 玉米 土壤 种植',top_k=5)]
                finally:index.close()
        for ref in references.values():
            if file_hash(local(root,ref['path']))!=ref['sha256']:raise ValueError('input changed during release')
        for path,sha in raw_files.items():
            if file_hash(Path(path))!=sha:raise ValueError('source changed during release')
        if file_hash(Path(__file__))!=implementation_sha or file_hash(config_path)!=config_sha:raise ValueError('implementation/config changed during release')
        atomic_json(staging/'consumption.json',result);destination.parent.mkdir(parents=True,exist_ok=True);staging.rename(destination)
        manifests.mkdir(parents=True);atomic_json(manifests/'consumption.json',result);return result
