"""Run the narrow article-licensed v2 acquisition index release."""
import argparse
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.acquisition_wave import release
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--base-run',required=True)
ap.add_argument('--plan',type=Path,required=True)
ap.add_argument('--output-id',required=True)
ap.add_argument('--source-ledger',required=True)
args=ap.parse_args()
print(json.dumps(release(ROOT,args.base_run,args.plan,args.output_id,args.source_ledger),ensure_ascii=False,indent=2))
