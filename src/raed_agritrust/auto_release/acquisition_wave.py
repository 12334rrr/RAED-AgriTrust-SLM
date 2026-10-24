"""Narrow v2 index release for new article-licensed JATS bodies.

Reuses v2 ledgers, purpose gates and BM25. Frozen v1 stays unchanged; this
release does not grant training/distillation/redistribution/external transfer.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import sqlite3
from types import SimpleNamespace
from .ledger_v2 import build_v2_record,write_v2_ledger,AutoLedger
from .protocol import purpose_decision_v2,quality_v2_codes_for_text
from .index_v2 import build_sharded_index,ShardedBM25Index
from ..data_pipeline.contract import file_hash,validate_chunk
from ..data_pipeline.inventory import atomic_json,now
from ..data_pipeline.jats import content,read
from ..data_pipeline.store import Store
from ..data_pipeline.pipeline import final_record
from ..acquisition import validate_asset
from ..sources import PURPOSES


def article_basis(root,obj):
    path=root/obj['path']
    validate_asset(path,obj,32*2**20)
    _,meta,_,_=content(read(path))
    matched=[r for r in meta['license_declarations'] if re.search(
        r'https?://creativecommons.org/licenses/by/4\.0/?',(r.get('href') or '')+' '+r['text'])]
    if obj.get('license_name')!='CC BY' or len(matched)!=1 or len(meta['license_declarations'])!=1:
        raise ValueError('metadata and exact article CC BY 4.0 scope do not agree')
    if meta.get('article_type') in ('retraction','correction','expression-of-concern'):
        raise ValueError('retraction/correction is not ordinary research evidence')
    refs=obj['rights_evidence_refs']
    if len(refs)!=1 or file_hash(root/refs[0])!=obj['metadata_sha256']:
        raise ValueError('article metadata evidence changed')
    upstream=json.loads((root/refs[0]).read_text())
    if upstream.get('license_code')!='CC BY' or not upstream.get('is_pmc_openaccess') or upstream.get('is_retracted'):
        raise ValueError('PMC OA license or retraction evidence mismatch')
    return {'article_sha256':file_hash(path),'metadata_sha256':obj['metadata_sha256'],
        'article_license':matched[0],'scope':'article XML body text; no media or product endorsements',
        'canonical_url':'https://pmc.ncbi.nlm.nih.gov/articles/'+obj['object_id'].split('.')[0]+'/',
        'source_url':obj['url'],'metadata_ref':refs[0],
        'verdict':{p:('yes' if p in ('download','index') else 'unknown') for p in PURPOSES}}


def release(root,base_run,plan_path,out_id,source_ledger):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',out_id):raise ValueError('unsafe output ID')
    base=root/'data/quarantine/full-unification'/base_run
    if not (root/'data/processed/full-unification'/base_run/'COMPLETED').exists():
        raise ValueError('complete normalization is required')
    out=root/'data/processed/acquisition-release'/out_id
    if out.exists():raise FileExistsError('immutable release exists')
    out.mkdir(parents=True)
    manifest=root/'data/manifests'/out_id;interim=root/'data/interim'/out_id
    manifest.mkdir(parents=True,exist_ok=True);interim.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(base.resolve().as_uri()+'/state.sqlite?mode=ro',uri=True)
    db.execute('PRAGMA query_only=ON')
    store=SimpleNamespace(db=db)
    mapped={}
    for payload, in db.execute('SELECT payload FROM records'):
        row=Store.unpack(payload);mapped[row['upstream_locator']['path']]=row['source_id']
    original_ledger=root/source_ledger
    original={r['source_id']:r for r in json.loads(original_ledger.read_text())['records']}
    researched=[];verified=[];rights_quarantined=[]
    for obj in json.loads(plan_path.read_text())['objects']:
        if obj['path'] not in mapped:continue
        sid=mapped[obj['path']];source=deepcopy(original[sid])
        try:
            basis=article_basis(root,obj)
        except ValueError as exc:
            rights_quarantined.append({'object_id':obj['object_id'],'reason':str(exc)})
            continue
        source['rights']=basis['verdict']
        research_ref=interim/('_research-'+sid+'.json');audit_ref=interim/('_audit-'+sid+'.json')
        atomic_json(research_ref,dict(source=source,basis=basis,review_method='official_source_checked',human_review_performed=False))
        audit=dict(verdict_recheck=basis['verdict'],license_family='CC-BY',license_version='4.0',
            attribution_required=True,sharealike=False,noncommercial_only=False,ai_use_ban=False,revocable=False,
            actual_article_sha256=basis['article_sha256'],metadata_sha256=basis['metadata_sha256'],
            license_statement=basis['article_license'],scope=basis['scope'])
        atomic_json(audit_ref,audit)
        record=build_v2_record(source,audit,run_id=out_id,auto_identity='automated-official-source-check:acquisition-wave-v1',
            reviewed_at='2026-10-24',valid_until='2027-01-24',audit_rel=audit_ref.relative_to(root).as_posix(),
            audit_sha256=file_hash(audit_ref),research_rel=research_ref.relative_to(root).as_posix(),
            research_sha256=file_hash(research_ref),supersede_ref=source_ledger+'#source_id='+sid)
        researched.append(source);verified.append(record)
    research_ledger=manifest/'sources.researched.json'
    atomic_json(research_ledger,{'schema_version':'1.0','records':researched})
    v2ledger=manifest/'sources.auto-verified.json'
    write_v2_ledger(root,v2ledger,verified,run_id=out_id,reviewed_at='2026-10-24')
    ledger=AutoLedger(root,[source_ledger],research_ledger.relative_to(root).as_posix(),v2ledger.relative_to(root).as_posix())
    accepted,quarantined=0,0;ids=set()
    corpus=out/'knowledge_corpus.jsonl'
    with corpus.open('w',encoding='utf-8',newline='\n') as f,(out/'purpose_decisions.jsonl').open('w',encoding='utf-8',newline='\n') as audit:
        for payload, in db.execute('SELECT payload FROM chunks'):
            chunk=json.loads(payload)
            parent=db.execute('SELECT payload FROM records WHERE rid=?',(chunk['record_id'],)).fetchone()
            row=final_record(store,Store.unpack(parent[0]));validate_chunk(chunk,row)
            permission=ledger.decisions([row['source_id']] if row.get('source_id') else [])
            verdict=purpose_decision_v2(rights_purposes=permission['purposes'],state=row['quality']['terminal_state'],
                benchmark=row['metadata']['benchmark_group'],risk=int(row['quality']['rule_signals']['high_risk']),
                split=row['split'],quality_extra=quality_v2_codes_for_text(chunk['text']))
            if row['metadata'].get('content_format')=='wikitext_lossless':
                verdict['index']={'eligible':False,'reason_codes':['unexpanded_wikitext_not_approved_for_index']}
            audit.write(json.dumps(dict(chunk_id=chunk['chunk_id'],purposes=verdict,rights_ref=permission['decision_ref'],
                review_basis=['official_source_checked','exact_span_checked','structured_rule_checked'],human_review_performed=False),ensure_ascii=False)+'\n')
            if verdict['index']['eligible']:
                if chunk['chunk_id'] in ids:raise ValueError('duplicate index ID')
                ids.add(chunk['chunk_id']);accepted+=1
                f.write(json.dumps({**chunk,'rights_decision_ref':permission['decision_ref'],
                    'source_attribution':row['metadata'].get('doi') or row['metadata'].get('pmcid'),
                    'license':'CC-BY-4.0','review_basis':'exact_span_checked','human_review_performed':False,
                    'evidence_level':'research_fulltext_uncalibrated'},ensure_ascii=False)+'\n')
            else:quarantined+=1
    cross_row=db.execute("SELECT value FROM meta WHERE key='cross_snapshot_metrics'").fetchone()
    db.close()
    atomic_json(out/'indexed_chunk_ids.json',sorted(ids))
    result={'schema_version':'acquisition-index-release-v1','base_run':base_run,'output_id':out_id,
        'status':'partial_ready' if accepted else 'no_usable_data','scope':'article-body lexical index only',
        'index_eligible_chunks':accepted,'index_quarantined_chunks':quarantined,
        'train':0,'distillation_generated':0,'formal_R1':0,'formal_R3':0,'formal_R4':0,
        'rights_quarantined_objects':rights_quarantined,
        'expert_calibration':'not_measured','near_duplicate_recall':'not_measured','at':now(),
        'cross_snapshot_metrics':json.loads(cross_row[0]) if cross_row else None,
        'corpus_sha256':file_hash(corpus),'ledger_sha256':file_hash(v2ledger)}
    if accepted:
        build_sharded_index(corpus,out/'index',n_shards=4,corpus_sha256=result['corpus_sha256'])
        index=ShardedBM25Index(out/'index')
        indexed={cid for connection in index._connections() for cid, in connection.execute('SELECT chunk_id FROM docs')}
        if indexed!=ids:raise ValueError('eligible/index ID reconciliation failed')
        hits=index.search('maize DUS spatial stability',top_k=5)
        result['loader_smoke_hits']=[dict(chunk_id=h.chunk_id,score=h.score) for h in hits]
        result['indexed_id_coverage']=len(indexed)/accepted
        index.close()
    atomic_json(out/'consumption.json',result);atomic_json(manifest/'consumption.json',result)
    return result
