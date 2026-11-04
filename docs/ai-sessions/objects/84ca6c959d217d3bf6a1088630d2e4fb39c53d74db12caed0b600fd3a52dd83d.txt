"""Build/verify a new safety-scoped reference version; preserve previous data."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.reference_safety import build,check
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.inventory import atomic_json
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id');p.add_argument('--manifest');p.add_argument('--activate',action='store_true');a=p.parse_args()
try:
 if bool(a.run_id)==bool(a.manifest):p.error('provide either --run-id or --manifest')
 path=build(a.root,a.run_id)if a.run_id else a.manifest;result=check(a.root,path)
 if a.activate:atomic_json(Path(a.root)/'data/manifests/active-reference-library.json',dict(schema_version='active-local-reference-library-v1',manifest=binding(Path(a.root).resolve(),Path(path).resolve())))
 print(json.dumps(result,ensure_ascii=False,indent=2))
except(ValueError,OSError,KeyError,StopIteration)as e:p.exit(1,str(e)+'\n')
