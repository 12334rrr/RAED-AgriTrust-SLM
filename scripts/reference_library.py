"""Build, check or query an actual local-reference data release."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.reference_library import build,verify_release,Library
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.inventory import atomic_json
p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
for name in ('build','verify','query'):
 a=sub.add_parser(name);a.add_argument('--root',default='.')
 if name=='build':
  a.add_argument('--config',required=True);a.add_argument('--run-id',required=True);a.add_argument('--activate',action='store_true')
 elif name=='verify':a.add_argument('--manifest',required=True)
 else:a.add_argument('--query',default='');a.add_argument('--language',choices=['','zh','en'],default='')
a=p.parse_args()
try:
 if a.command=='build':
  path=build(a.root,a.config,a.run_id);result=verify_release(a.root,path)
  if a.activate:atomic_json(Path(a.root)/'data/manifests/active-reference-library.json',dict(schema_version='active-local-reference-library-v1',manifest=binding(Path(a.root).resolve(),path)))
 elif a.command=='verify':result=verify_release(a.root,a.manifest)
 else:
  lib=Library(a.root)
  try:result=lib.page(a.query,a.language)
  finally:lib.close()
 print(json.dumps(result,ensure_ascii=False,indent=2))
except (ValueError,OSError,KeyError,StopIteration) as e:p.exit(1,str(e)+'\n')
