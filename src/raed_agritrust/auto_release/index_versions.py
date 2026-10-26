"""Resolve explicitly configured immutable local index replacements."""
import json
from .agris_metadata import local
from ..data_pipeline.contract import file_hash


def replacement(root, run_id):
    registry=root/'data/manifests/active-index-versions.json'
    if not registry.exists():return None
    cfg=json.loads(registry.read_text())
    if cfg['schema_version']!='active-index-versions-v1':raise ValueError('unsupported index version registry')
    ref=cfg['replacements'].get(run_id)
    if ref is None:return None
    if ref.get('blocked_pending_scope_recheck'):raise ValueError('index scope recheck in progress; legacy fallback disabled')
    previous_id,previous_sha=run_id,ref['prior_corpus_sha256']
    for link in ref.get('lineage',[ref]):
        manifest=local(root,link['consumption_path'])
        if file_hash(manifest)!=link['consumption_sha256']:raise ValueError('replacement manifest changed')
        data=json.loads(manifest.read_text())
        if (data['output_id']!=link['output_id'] or data['supersedes']!=[previous_id]
                or data['prior_corpus_sha256']!=previous_sha):raise ValueError('replacement lineage mismatch')
        previous_id,previous_sha=data['output_id'],data['corpus_sha256']
    if previous_id!=ref['output_id']:raise ValueError('replacement endpoint mismatch')
    old=local(root,ref['prior_corpus_path']);corpus=local(root,ref['corpus_path']);index=local(root,ref['index_path'])
    if file_hash(old)!=ref['prior_corpus_sha256'] or file_hash(corpus)!=data['corpus_sha256']:
        raise ValueError('replacement/previous immutable corpus changed')
    actual=json.loads((index/'manifest.json').read_text())
    if actual['corpus_sha256']!=data['corpus_sha256']:raise ValueError('replacement index binding mismatch')
    return dict(output_id=ref['output_id'],corpus=corpus,index=index,consumption=data)
