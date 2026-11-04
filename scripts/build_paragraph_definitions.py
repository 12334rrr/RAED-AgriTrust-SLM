"""Build, fully verify and optionally activate source-quoted definition SFT."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.paragraph_definition_training import build,verify_release
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.inventory import atomic_json
p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
for name in ('build','verify'):
 a=sub.add_parser(name);a.add_argument('--root',default='.')
 if name=='build':a.add_argument('--config',required=True);a.add_argument('--run-id',required=True)
 else:a.add_argument('--manifest',required=True);a.add_argument('--activate',action='store_true')
a=p.parse_args()
try:
 if a.command=='build':result=dict(manifest=str(build(a.root,a.config,a.run_id)))
 else:
  result=verify_release(a.root,a.manifest)
  if a.activate:atomic_json(Path(a.root)/'data/manifests/active-source-bound-training.json',dict(schema_version='active-source-bound-training-v1',manifest=binding(Path(a.root).resolve(),Path(a.manifest).resolve())))
 print(json.dumps(result,ensure_ascii=False,indent=2))
except(ValueError,OSError,KeyError,StopIteration)as e:p.exit(1,str(e)+'\n')
