"""Create a replacement narrative index from a completed PMC batch."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.licensed_articles import release

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('base-run','output-id','source-ledger','supersedes'):ap.add_argument('--'+name,required=True)
    ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--config',type=Path,required=True)
    args=ap.parse_args()
    print(json.dumps(release(ROOT,args.base_run,args.output_id,args.plan,args.source_ledger,args.config,args.supersedes),ensure_ascii=False,indent=2))
