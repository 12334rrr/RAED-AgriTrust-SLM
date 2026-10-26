"""Restrict restored legacy abstracts using the frozen current AGRIS scope rules."""
from pathlib import Path
import json
import re
import sqlite3
from functools import lru_cache
from collections import Counter
from ..acquisition import lease
from ..data_pipeline.contract import file_hash,digest
from ..data_pipeline.store import Store
from ..data_pipeline.inventory import atomic_json,now
from . import agris_metadata
from .agris_metadata import local,abstract_codes
from .index_v2 import build_sharded_index,ShardedBM25Index


def release(root,config_path,output_id):
    root=Path(root).resolve();cfg=json.loads(config_path.read_text())
    if cfg['schema_version']!='legacy-abstract-scope-release-v1' or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',output_id):raise ValueError('invalid scope release config/id')
    interim=root/'data/interim'/output_id;destination=root/'data/processed/acquisition-release'/output_id;manifests=root/'data/manifests'/output_id
    with lease(interim/'_worker.lock'):
        if destination.exists() or manifests.exists():raise FileExistsError('immutable scope release exists')
        bindings={**cfg['inputs'],'module':{'path':str(Path(__file__).relative_to(root)),'sha256':file_hash(Path(__file__))},'classifier':{'path':str(Path(agris_metadata.__file__).relative_to(root)),'sha256':file_hash(Path(agris_metadata.__file__))},'config':{'path':str(config_path.relative_to(root)),'sha256':file_hash(config_path)}}
        def verify():
            for ref in bindings.values():
                if file_hash(local(root,ref['path']))!=ref['sha256']:raise ValueError('scope input changed: '+ref['path'])
        verify();prior=json.loads(local(root,cfg['inputs']['consumption']['path']).read_text());assert prior['output_id']==cfg['supersedes'] and prior['corpus_sha256']==cfg['inputs']['corpus']['sha256']
        staging=interim/'_release';staging.mkdir();corpus=staging/'knowledge_corpus.jsonl';ids=set();quarantine=Counter();datasets=Counter();raws={};removed=0;checked=0
        with sqlite3.connect(local(root,cfg['inputs']['database']['path']).as_uri()+'?mode=ro',uri=True) as db:
            db.execute('PRAGMA query_only=ON')
            @lru_cache(maxsize=256)
            def parent(rid):return Store.unpack(db.execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()[0])
            with local(root,cfg['inputs']['corpus']['path']).open() as source,corpus.open('w') as out,(staging/'scope_decisions.jsonl').open('w') as decisions:
                for line in source:
                    c=json.loads(line);codes=[]
                    if c['origin_dataset']=='AGRIS-ODS':
                        r=parent(c['record_id']);path=r['upstream_locator']['path'];sha=r['source_hash']
                        if path not in raws:
                            if file_hash(local(root,path))!=sha:raise ValueError('AGRIS original changed')
                            raws[path]=sha
                        codes=abstract_codes(r,c,{path:{'sha256':sha}},cfg['rules']);checked+=1
                    if codes:removed+=1;quarantine.update(codes);decisions.write(json.dumps(dict(chunk_id=c['chunk_id'],eligible=False,reasons=codes))+'\n');continue
                    ids.add(c['chunk_id']);datasets[c['origin_dataset']]+=1;out.write(line)
            result=dict(schema_version='acquisition-index-release-v2',status='partial_ready',at=now(),output_id=output_id,base_run=prior['base_run'],supersedes=[prior['output_id']],prior_corpus_sha256=prior['corpus_sha256'],retained_vs_prior=len(ids),newly_indexed_vs_prior=0,removed_vs_prior=removed,index_eligible_chunks=len(ids),index_quarantined_chunks=removed,quarantine_reason_counts=dict(quarantine),by_dataset=dict(datasets),abstract_chunks_scope_checked=checked,source_packages_checked=len(raws),raw_package_hashes=raws,inputs=bindings,corpus_sha256=file_hash(corpus),formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,expert_calibration='not_measured',near_duplicate_recall='not_measured',scope='Verified legacy provenance plus restrictive per-field AGRIS metadata rules; QA remains uncalibrated. No new downstream-purpose grant.')
            build_sharded_index(corpus,staging/'index',n_shards=cfg['index_shards'],corpus_sha256=result['corpus_sha256']);index=ShardedBM25Index(staging/'index')
            try:
                actual={cid for conn in index._connections() for cid, in conn.execute('SELECT chunk_id FROM docs')}
                if actual!=ids:raise ValueError('restricted index ID mismatch')
                result['indexed_id_coverage']=1.0;result['loader_smoke_hits']=[dict(chunk_id=h.chunk_id,score=h.score) for h in index.search('小麦 土壤',top_k=5)]
            finally:index.close()
        verify()
        for path,sha in raws.items():
            if file_hash(local(root,path))!=sha:raise ValueError('AGRIS raw changed during restriction')
        atomic_json(staging/'consumption.json',result);destination.parent.mkdir(parents=True,exist_ok=True);staging.rename(destination);manifests.mkdir(parents=True);atomic_json(manifests/'consumption.json',result);return result
