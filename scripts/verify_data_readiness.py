"""Unified current readiness; exit 2 means data requirements remain incomplete."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_readiness import create, verify
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',default='.')
g=p.add_mutually_exclusive_group(required=True)
g.add_argument('--run-id');g.add_argument('--manifest')
p.add_argument('--integrity-only',action='store_true',help='Integrity only, not R1–R4 acceptance')
a=p.parse_args()
try:
    path=create(a.root,a.run_id) if a.run_id else a.manifest
    r=verify(a.root,path)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    raise SystemExit(0 if a.integrity_only else 2)
except (ValueError,OSError,KeyError,StopIteration) as e:
    p.exit(1,str(e)+'\n')
