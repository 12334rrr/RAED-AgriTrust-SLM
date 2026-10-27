"""Activate a locally audited canonical engineering index, with race checks."""
import json
from pathlib import Path

from ..acquisition import lease
from ..data_pipeline.contract import file_hash
from ..data_pipeline.inventory import atomic_json
from .agris_metadata import local
from .canonical_audit import VERSION


def activate(root,run_id,audit_path,expected_active_run):
    root=Path(root).resolve();audit_path=Path(audit_path).resolve()
    if not audit_path.is_relative_to(root/'docs/research'):
        raise ValueError('activation audit must be a local research report')
    audit_sha=file_hash(audit_path);report=json.loads(audit_path.read_text())
    if (report.get('schema_version')!=VERSION or report.get('status')!='passed'
            or report.get('run_id')!=run_id
            or report.get('actual_index_and_lookup_ids_equal_expected')is not True
            or report.get('all_original_usage_source_and_span_fields_preserved')is not True
            or report.get('full_original_row_fields_compared')is not True
            or report.get('closure_independently_recomputed')is not True):
        raise ValueError('independent full audit has not passed')
    manifest=local(root,f'data/manifests/{run_id}/consumption.json');manifest_sha=file_hash(manifest)
    m=json.loads(manifest.read_text());base=local(root,f'data/processed/acquisition-release/{run_id}')
    if (manifest_sha!=report['consumption_sha256'] or m.get('output_id')!=run_id
            or m.get('schema_version')!='consolidated-index-release-v1'
            or m.get('indexed_id_coverage')!=1.0
            or m.get('corpus_sha256')!=report['corpus_sha256']
            or m.get('config_sha256')!=report['config_sha256']
            or m.get('index_eligible_chunks')!=report['index_eligible_chunks']):
        raise ValueError('audited release binding changed')
    if m['index_eligible_chunks']<=0:
        raise ValueError('empty knowledge view cannot be activated as ready')
    if (file_hash(base/'consumption.json')!=manifest_sha
            or file_hash(base/'knowledge_corpus.jsonl')!=m['corpus_sha256']
            or file_hash(base/'lookup.sqlite')!=m['lookup_sha256']):
        raise ValueError('audited physical output changed')
    if file_hash(audit_path)!=audit_sha:raise ValueError('audit report changed during activation')
    with lease(root/'data/interim/consolidated-index-activation/_worker.lock'):
        pointer=local(root,'data/manifests/active-consolidated-index.json');old=json.loads(pointer.read_text())
        if old.get('run_id')!=expected_active_run:
            raise ValueError('active index advanced; refusing to overwrite another activation')
        if file_hash(local(root,old['consumption_path']))!=old['consumption_sha256']:
            raise ValueError('previous active manifest binding changed')
        result=dict(schema_version='active-consolidated-index-v1',run_id=run_id,
                    consumption_path=str(manifest.relative_to(root)),consumption_sha256=manifest_sha,
                    audit_path=str(audit_path.relative_to(root)),audit_sha256=audit_sha)
        atomic_json(pointer,result)
    return result
