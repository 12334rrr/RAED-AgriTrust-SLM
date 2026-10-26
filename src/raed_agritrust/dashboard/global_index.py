"""Read the explicitly activated consolidated local index."""
import json
from ..data_pipeline.contract import file_hash
from ..auto_release.agris_metadata import local
from ..auto_release.consolidated import query


def current(root,text=''):
    pointer=root/'data/manifests/active-consolidated-index.json'
    if not pointer.exists():return {'status':'not_ready','message':'统一索引正在构建和核验。'}
    ref=json.loads(pointer.read_text());manifest=local(root,ref['consumption_path'])
    if file_hash(manifest)!=ref['consumption_sha256']:raise ValueError('active consolidated manifest changed')
    data=json.loads(manifest.read_text())
    if data['schema_version']!='consolidated-index-release-v1' or data['output_id']!=ref['run_id']:raise ValueError('invalid current index selection')
    directory=root/'data/processed/acquisition-release'/ref['run_id']
    if file_hash(directory/'consumption.json')!=ref['consumption_sha256']:raise ValueError('published consolidated manifest changed')
    result=dict(status='ready',run_id=ref['run_id'],chunks=data['index_eligible_chunks'],cohort_count=data['cohort_count'],formal_R1=0,message='工程语料检索；独立事实质量和命中率尚未验收。')
    if text:result.update(query(root,ref['run_id'],text,5))
    return result
