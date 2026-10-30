"""Read a frozen selected index view without changing its membership or rights."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.selection_view import View
from raed_agritrust.data_pipeline.contract import file_hash

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id',required=True)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--query');choice.add_argument('--id')
    parser.add_argument('--top-k',type=int,default=5)
    args=parser.parse_args()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',args.run_id):parser.error('invalid run ID')
    base=ROOT/'data/processed/acquisition-release'/args.run_id
    manifest=ROOT/'data/manifests'/args.run_id/'consumption.json'
    if file_hash(manifest)!=file_hash(base/'consumption.json'):parser.error('published view manifest changed')
    view=View(ROOT,json.loads(manifest.read_text()),base)
    try:
        result=view.search(args.query,args.top_k)if args.query is not None else view.get(args.id)
        print(json.dumps(dict(run_id=args.run_id,result=result,formal_R1=0,
            scope='Frozen selected engineering corpus; source metadata may be unvalidated. No training, teacher or independent acceptance grant.'),ensure_ascii=False,indent=2))
    finally:view.close()
