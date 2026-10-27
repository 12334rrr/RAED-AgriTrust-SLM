"""Inventory literal crop/region mentions in one complete frozen index."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.coverage_audit import audit
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--run-id',required=True);ap.add_argument('--input-run',required=True)
    args=ap.parse_args();result=audit(ROOT,args.run_id,args.input_run)
    print(json.dumps(result,ensure_ascii=False,indent=2))
