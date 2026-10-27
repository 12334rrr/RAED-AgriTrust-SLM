"""Acquire and project frozen World Bank agricultural series as statistics."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.worldbank_series import harvest
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--config',required=True,type=Path);ap.add_argument('--run-id',required=True)
    args=ap.parse_args();print(json.dumps(harvest(ROOT,args.config,args.run_id),ensure_ascii=False,indent=2))
