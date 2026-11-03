"""Validate real, version-bound expert reviews without mutating frozen candidates."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.expert_reviews import import_reviews
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.')
    for key in ('package','reviews','roster','output'):p.add_argument('--'+key,required=True)
    args=p.parse_args()
    try:
        result=import_reviews(args.root,args.package,args.reviews,args.roster,args.output)
        print('imported',len(result),'items; expert reviewed',sum(r['review_status']=='expert_verified' for r in result))
    except (ValueError,KeyError,OSError) as e: p.exit(1,str(e)+'\n')
