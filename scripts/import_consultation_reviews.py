"""Import controlled expert consultation judgments; pending readiness exits nonzero."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.retrieval_annotation_reviews import import_reviews
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--pool-manifest',required=True);p.add_argument('--reviews',required=True);p.add_argument('--roster',required=True);p.add_argument('--run-id',required=True);p.add_argument('--require-reviewed',action='store_true');a=p.parse_args();r=import_reviews(a.root,a.pool_manifest,a.reviews,a.roster,a.run_id);print(json.dumps(r,ensure_ascii=False));raise SystemExit(2 if a.require_reviewed and r['pending_queries']else 0)
