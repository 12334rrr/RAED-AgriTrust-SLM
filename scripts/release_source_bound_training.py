"""Build or verify actual local knowledge and evidence-use SFT data."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.source_bound_training import build,verify_release
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.inventory import atomic_json
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--config');p.add_argument('--run-id');p.add_argument('--manifest');p.add_argument('--activate',action='store_true');a=p.parse_args()
try:
    if bool(a.manifest)==bool(a.config and a.run_id):p.error('choose --manifest or --config with --run-id')
    path=build(a.root,a.config,a.run_id)if a.config else a.manifest;r=verify_release(a.root,path)
    if a.activate:
        root=Path(a.root).resolve();atomic_json(root/'data/manifests/active-source-bound-training.json',dict(schema_version='active-source-bound-training-v1',manifest=binding(root,Path(path).resolve())))
    print(json.dumps(r,ensure_ascii=False,indent=2))
except(ValueError,OSError,KeyError,StopIteration)as e:p.exit(1,str(e)+'\n')
