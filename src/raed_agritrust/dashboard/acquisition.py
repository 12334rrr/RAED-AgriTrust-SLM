"""Read explicit acquisition run references, returning aggregate status only."""
from collections import Counter
import json
from pathlib import Path


def status(root: Path):
    registry=root/'data/manifests/acquisition-runs.json'
    if not registry.exists():return {'runs':[],'sources':[]}
    config=json.loads(registry.read_text())
    def read(rel):
        p=root/rel
        if (not rel.startswith(('data/interim/','data/manifests/','data/processed/'))
                or '..' in Path(rel).parts or '\\' in rel or p.is_symlink()
                or not p.resolve().is_relative_to(root.resolve())):
            raise ValueError('invalid acquisition status reference')
        return json.loads(p.read_text()) if p.exists() else None
    runs=[]
    for spec in config.get('runs',[]):
        payload=read(spec['status_ref'])
        if payload is None:
            runs.append({'name':spec['name'],'status':'not_started'})
            continue
        objects=payload.get('objects',[])
        runs.append({**{k:v for k,v in payload.items() if k in
            ('status','at','run_id','verified_objects','verified_bytes','requests','transferred_bytes','cost','teacher_calls',
             'index_eligible_chunks','index_quarantined_chunks','indexed_id_coverage','formal_R1','formal_R3','formal_R4',
             'expected_datasets','normalized_datasets','observation_rows','total_table_rows','triples','label_rows',
             'distinct_concepts_with_labels','scope','usage_status','catalog_count_mismatch_datasets','count_notice',
             'metadata_items','normalized_pages','expected_pages','item_versions','repeated_occurrences','changed_items',
             'parsed_pdfs','expected_verified_pdfs','failed_pdfs','pages','exact_fragment_mapping_pages',
             'fulltext_records','characters','verified_assets','expected_assets')},
             'name':spec['name'],'expected_objects':len(objects) if objects else None,
             'object_states':dict(Counter(o['state'] for o in objects)),
             'failures':[{'id':o['id'],'state':o['state'],'reason':o['error'],'next_retry_at':o.get('next_retry')}
                         for o in objects if o.get('error')][:30]})
    catalog=read(config['source_catalog'])
    return {'schema_version':'acquisition-dashboard-v1','runs':runs,
            'sources':[{k:s.get(k) for k in ('source_family_name','status','http_status','blocker','next_action')}
                       for s in (catalog or {}).get('sources',[])],
            'notice':'自动获取/解析与科研验收分开；正式R1/R3/R4未通过。'}
