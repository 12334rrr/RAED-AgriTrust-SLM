import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.consolidated import release,query
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--config',type=Path);ap.add_argument('--run-id',required=True);ap.add_argument('--query');ap.add_argument('--top-k',type=int,default=5);a=ap.parse_args()
    if a.query:result=query(ROOT,a.run_id,a.query,a.top_k)
    elif a.config:result=release(ROOT,a.config,a.run_id)
    else:ap.error('--config or --query required')
    print(json.dumps(result,ensure_ascii=False,indent=2))
