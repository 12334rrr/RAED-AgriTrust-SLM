"""Discover a frozen broad agricultural query, resuming cached date leaves."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.pmc_discovery import Discovery

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',required=True,type=Path)
    ap.add_argument('--run-id',required=True)
    args=ap.parse_args()
    directory=ROOT/'data/interim'/args.run_id
    manifest=ROOT/'data/manifests'/args.run_id/'search-partitions.json'
    if manifest.exists() and json.loads(manifest.read_text())['status']=='selected_partitions_complete':
        raise FileExistsError('completed discovery is frozen')
    with lease(directory/'_worker.lock'):
        discovery=Discovery(directory,json.loads(args.config.read_text()))
        result=discovery.run()
        ids=directory/'_search-all-selected.json'
        atomic_json(ids,{'esearchresult':{'count':str(len(discovery.ids)),'idlist':sorted(discovery.ids,key=int)}})
        result['ids_path']=str(ids.relative_to(ROOT))
        atomic_json(manifest,result)
        print(json.dumps({k:v for k,v in result.items() if k!='partitions'},indent=2))
