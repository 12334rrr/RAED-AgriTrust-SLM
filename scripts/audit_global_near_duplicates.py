"""Run a frozen-corpus lexical duplicate/leakage audit without altering indices."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.near_duplicate_audit import run

if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',required=True,type=Path)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=24)
    args=ap.parse_args()
    print(json.dumps(run(ROOT,args.config,args.run_id,args.max_hours),ensure_ascii=False,indent=2))
