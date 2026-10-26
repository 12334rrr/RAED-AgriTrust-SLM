"""Build a new legacy retrieval corpus with verified source/family/span fields."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.legacy_provenance import release

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output-id',required=True);ap.add_argument('--config',type=Path,required=True)
    args=ap.parse_args();print(json.dumps(release(ROOT,args.output_id,args.config),ensure_ascii=False,indent=2))
