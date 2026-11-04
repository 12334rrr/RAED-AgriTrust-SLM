"""Build/verify actual R1 per-row qualification evidence, never a count shortcut."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.knowledge_quality import build,verify_qualification
p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
for name in('build','verify'):
 s=sub.add_parser(name);s.add_argument('--root',default='.')
 if name=='build':
  for k in('protocol','reviews','roster','run-id'):s.add_argument('--'+k,required=True)
 else:s.add_argument('--manifest',required=True)
a=p.parse_args()
try:
 path=build(a.root,a.protocol,a.reviews,a.roster,a.run_id)if a.action=='build'else a.manifest
 result=verify_qualification(a.root,path);print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result['status']=='passed'else 2)
except(ValueError,OSError,KeyError,StopIteration)as e:p.exit(1,str(e)+'\n')
