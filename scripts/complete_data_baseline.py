"""Build a local remediation ledger or verify its frozen acceptance blockers."""
import argparse
import json
import sqlite3
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import build, accept

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.')
    sub=p.add_subparsers(dest='command',required=True)
    b=sub.add_parser('build'); b.add_argument('--run-id',required=True)
    a=sub.add_parser('accept'); a.add_argument('--manifest',required=True)
    args=p.parse_args()
    try:
        result=build(args.root,args.run_id) if args.command=='build' else accept(args.root,args.manifest)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if args.command=='build' else 2
    except (ValueError,OSError,KeyError,sqlite3.Error) as e:
        print(json.dumps({'status':'failed','error':str(e)},ensure_ascii=False));return 1

if __name__=='__main__':
    raise SystemExit(main())
