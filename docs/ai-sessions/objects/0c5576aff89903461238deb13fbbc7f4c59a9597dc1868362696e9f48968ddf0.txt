"""Consume a frozen documented public OAI metadata partition into quarantine."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.figshare_oai import harvest
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--config',required=True,type=Path);ap.add_argument('--run-id',required=True)
    args=ap.parse_args();result=harvest(ROOT,args.config,args.run_id)
    print(json.dumps(result,ensure_ascii=False,indent=2))
