"""Pool frozen dev/test consultation candidates for rank-blind source review."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.retrieval_annotation_pool import build
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--query-manifest',required=True);p.add_argument('--source-manifest',required=True);p.add_argument('--run-id',required=True);a=p.parse_args();print(json.dumps(build(a.root,a.query_manifest,a.source_manifest,a.run_id),ensure_ascii=False))
