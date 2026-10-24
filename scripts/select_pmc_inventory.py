"""Join a frozen PMC topic ID set to every shard of an official daily inventory."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--plan',required=True,type=Path);ap.add_argument('--search',required=True,type=Path)
    ap.add_argument('--run-id',required=True);args=ap.parse_args()
    plan=json.loads(args.plan.read_text());ids=set(json.loads(args.search.read_text())['esearchresult']['idlist'])
    versions={};rows=0;inputs=[]
    queue=json.loads((ROOT/'data/interim'/plan['run_id']/'_status.json').read_text())
    if queue['status']!='snapshot_complete':raise ValueError('inventory acquisition incomplete')
    verified={o['id']:o['sha256'] for o in queue['objects']}
    for spec in plan['objects']:
        if spec['format']!='gzip':continue
        path=ROOT/spec['path'];sha=file_hash(path)
        if sha!=verified[spec['object_id']]:raise ValueError('inventory source drift')
        inputs.append(dict(path=spec['path'],sha256=sha))
        with gzip.open(path,'rt',encoding='utf-8',newline='') as f:
            for row in csv.reader(f,strict=True):
                rows+=1
                if len(row)!=4 or row[0]!='pmc-oa-opendata':raise ValueError('unexpected official inventory schema')
                key=unquote(row[1]);match=re.fullmatch(r'metadata/PMC(\d+)\.(\d+)\.json',key)
                if not match:raise ValueError('unexpected metadata key in inventory')
                pid,version=match[1],int(match[2])
                if pid not in ids:continue
                etag=row[3].strip('"')
                if not re.fullmatch('[0-9a-f]{32}',etag):raise ValueError('metadata ETag not a whole-object MD5')
                if pid not in versions or version>versions[pid]['version']:
                    versions[pid]=dict(version=version,metadata_key=key,metadata_md5=etag,last_modified=row[2])
        print(json.dumps(dict(shard=spec['object_id'],rows=rows,selected=len(versions))),flush=True)
    output=ROOT/'data/interim'/args.run_id/'_selected-versions.json'
    atomic_json(output,dict(selected_versions=versions,missing_from_inventory=sorted(ids-set(versions),key=int)))
    atomic_json(ROOT/'data/manifests'/args.run_id/'selection.json',dict(schema_version='pmc-inventory-selection-v1',status='selected_inventory_complete',
        at=now(),inventory_plan=str(args.plan),inventory_rows=rows,inventory_inputs=inputs,topic_ids=len(ids),matched_ids=len(versions),
        missing_ids=len(ids-set(versions)),multiple_version_latest_selected=sum(x['version']>1 for x in versions.values()),
        search_sha256=file_hash(args.search),selection_path=str(output.relative_to(ROOT)),selection_sha256=file_hash(output),
        scope='Highest numerical version present in frozen 2026-10-23 inventory; later additions/changes require fresh evidence; title/license/retraction still checked per version'))
