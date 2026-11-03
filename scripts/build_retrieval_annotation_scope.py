"""Build test-split original-source candidates for annotation, not R2 acceptance."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.retrieval_annotation_scope import build
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True);a=p.parse_args();print(json.dumps(build(a.root,a.run_id),ensure_ascii=False))
