"""Read explicit acquisition run references, returning aggregate status only."""
from collections import Counter
import json
from pathlib import Path
import re
from ..data_pipeline.contract import file_hash

RELEASE_SCHEMAS = ('acquisition-index-release-v1', 'acquisition-index-release-v2',
                   'agris-metadata-index-release-v1','consolidated-index-release-v1','frozen-selection-index-view-v1')

def live_lease(path):
    """Observe an actual exclusive OS lease, never a historical PID/lock file."""
    if not path.is_file() or path.is_symlink():return False
    try:
        import fcntl
        with path.open('rb') as handle:
            try:fcntl.flock(handle,fcntl.LOCK_SH|fcntl.LOCK_NB)
            except BlockingIOError:return True
        return False
    except (ImportError,OSError):
        return None  # Unsupported/unreadable is not proof of a live process.


def status(root: Path):
    registry=root/'data/manifests/acquisition-runs.json'
    if not registry.exists():return {'runs':[],'sources':[]}
    config=json.loads(registry.read_text())
    def read(rel):
        p=root/rel
        if (not rel.startswith(('data/interim/','data/manifests/','data/processed/','docs/research/full-unification/'))
                or '..' in Path(rel).parts or '\\' in rel or p.is_symlink()
                or not p.resolve().is_relative_to(root.resolve())):
            raise ValueError('invalid acquisition status reference')
        return json.loads(p.read_text()) if p.exists() else None
    specs=[dict(s) for s in config.get('runs',[])];known={s['status_ref'] for s in specs}
    # Consumption is atomically published only after the real index-ID check.
    # Discover finished waves that were not yet manually added to the registry.
    for path in sorted((root/'data/manifests').glob('*index/consumption.json')):
        rel=path.relative_to(root).as_posix()
        if rel not in known:
            published=read(rel)
            if published and published.get('schema_version') in RELEASE_SCHEMAS:
                previous=next((s for s in specs if Path(s['status_ref']).parent.name==path.parent.name),None)
                if previous:
                    previous['status_ref']=rel  # Prefer terminal consumption over its former interim phase.
                else:specs.append({'name':path.parent.name+' · 自动索引发布（非课题验收）','status_ref':rel})
    runs=[];releases={}
    for spec in specs:
        payload=read(spec['status_ref'])
        if payload is None:
            runs.append({'name':spec['name'],'status':'not_started'})
            continue
        if spec['status_ref'].startswith('data/interim/'):
            run=Path(spec['status_ref']).parent.name
            if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run):raise ValueError('invalid acquisition run ID')
            if payload.get('status')=='normalizing' and read(f'data/processed/full-unification/{run}/COMPLETED') is not None:
                report=read(f'docs/research/full-unification/{run}/reviewed-summary.json') or {}
                finished=read(f'data/processed/full-unification/{run}/run_manifest.json') or {}
                counts=report.get('counts',{})
                payload={**payload,'observed_status':payload['status'],'status':'normalization_completed',
                         'normalization_completed':True,'normalized_records':counts.get('canonical_unique_records'),
                         'candidate_unique_chunks':counts.get('candidate_unique_chunks'),
                         'at':finished.get('finished_at',payload.get('at'))}
            if payload.get('status')=='waiting_for_completed_normalization' and live_lease(root/'data/interim'/run/'_worker.lock'):
                corpus=root/'data/interim'/run/'_release/knowledge_corpus.jsonl'
                payload={**payload,'observed_status':payload['status'],'status':'release_in_progress',
                         'live_lease':True,'staged_corpus_bytes':corpus.stat().st_size if corpus.is_file() and not corpus.is_symlink() else None}
        objects=payload.get('objects',[])
        release_id=Path(spec['status_ref']).parent.name
        if payload.get('schema_version') in RELEASE_SCHEMAS:
            releases[release_id]=(payload,len(runs))
        runs.append({**{k:v for k,v in payload.items() if k in
            ('status','at','run_id','verified_objects','verified_bytes','requests','transferred_bytes','cost','teacher_calls',
             'index_eligible_chunks','index_quarantined_chunks','indexed_id_coverage','formal_R1','formal_R3','formal_R4',
             'expected_datasets','normalized_datasets','observation_rows','total_table_rows','triples','label_rows',
             'distinct_concepts_with_labels','scope','usage_status','catalog_count_mismatch_datasets','count_notice',
             'metadata_items','normalized_pages','expected_pages','item_versions','repeated_occurrences','changed_items',
             'parsed_pdfs','expected_verified_pdfs','failed_pdfs','pages','exact_fragment_mapping_pages',
             'fulltext_records','characters','verified_assets','expected_assets','observed_status',
             'normalization_completed','normalized_records','candidate_unique_chunks','live_lease','staged_corpus_bytes',
             'parsed_records','parsed_characters','parse_failed','parent_contexts','context_chunks',
             'expected_unique_urls','unacquired_urls','parsed_abstract_records','parse_review_records','parse_failures',
             'completed_batches','audit_records','lexical_relations','potential_cross_split_components','potential_cross_split_records',
             'output_id','supersedes','retained_vs_prior','newly_indexed_vs_prior','removed_vs_prior','by_license',
             'index_role','cohort_count','input_cohorts','exact_duplicate_rows','index_quarantined_unique_texts')},
             'name':spec['name'],'expected_objects':len(objects) if objects else None,
             'object_states':dict(Counter(o['state'] for o in objects)),
             'failures':[{'id':o['id'],'state':o['state'],'reason':o['error'],'next_retry_at':o.get('next_retry')}
                         for o in objects if o.get('error')][:30]})
    # Preserve history while marking replacement versions as a single cohort.
    # A name alone is not enough: both immutable corpus and base must agree.
    for release_id,(payload,index) in releases.items():
        runs[index]['active_release']=True
    for release_id,(payload,index) in releases.items():
        for prior_id in payload.get('supersedes',[]):
            prior=releases.get(prior_id)
            legacy_binding=(prior and prior_id!=release_id and payload.get('base_run')
                    and payload['base_run']==prior[0].get('base_run')
                    and payload.get('prior_corpus_sha256')
                    and payload['prior_corpus_sha256']==prior[0].get('corpus_sha256'))
            frozen_input=payload.get('input',{})
            replacement_binding=False
            if prior and prior_id!=release_id and isinstance(frozen_input,dict)and frozen_input.get('run_id')==prior_id and frozen_input.get('sha256')==prior[0].get('corpus_sha256'):
                relative=frozen_input.get('consumption_path','')
                if relative==f'data/manifests/{prior_id}/consumption.json'and read(relative)==prior[0]:
                    replacement_binding=file_hash(root/relative)==frozen_input.get('consumption_sha256')
            if legacy_binding or replacement_binding:
                runs[prior[1]]['active_release']=False
                runs[prior[1]].setdefault('superseded_by',[]).append(release_id)
    active=read('data/manifests/active-consolidated-index.json')
    if active:
        active_manifest=read(active.get('consumption_path',''))
        if active_manifest and file_hash(root/active['consumption_path'])==active.get('consumption_sha256')and active_manifest.get('output_id')==active.get('run_id'):
            for row in runs:
                context_run=row.get('run_id')or row.get('output_id')
                if row.get('parent_contexts')is not None and context_run and context_run!=active['run_id']:
                    row['active_release']=False
            for release_id,(payload,index)in releases.items():
                if payload.get('index_role')=='consolidated_view':
                    runs[index]['active_release']=release_id==active['run_id']
    catalog=read(config['source_catalog'])
    return {'schema_version':'acquisition-dashboard-v1','runs':runs,
            'sources':[{k:s.get(k) for k in ('source_family_name','status','http_status','blocker','next_action')}
                       for s in (catalog or {}).get('sources',[])],
            'notice':'自动获取/解析与科研验收分开；正式R1/R3/R4未通过。'}
