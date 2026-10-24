"""Read exact FAOSTAT fields, units and flags from a normalized local archive."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.statistics_assets import query_table

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--database',required=True,type=Path)
    ap.add_argument('--area');ap.add_argument('--item');ap.add_argument('--element');ap.add_argument('--year')
    ap.add_argument('--limit',type=int,default=10)
    args=ap.parse_args()
    filters={k:getattr(args,k.lower()) for k in ('Area','Item','Element','Year') if getattr(args,k.lower()) is not None}
    print(json.dumps(query_table(args.database,filters=filters,limit=args.limit),ensure_ascii=False,indent=2))
