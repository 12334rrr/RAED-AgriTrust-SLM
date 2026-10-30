"""Publish a scope/quality/rights-gated, source-exact Wiki prose index leaf."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.wiki_prose import release
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--config',type=Path,required=True);p.add_argument('--output-id',required=True);a=p.parse_args()
    print(json.dumps(release(a.root,a.config,a.output_id),ensure_ascii=False,indent=2))
