"""Consume a frozen public World Bank document discovery query."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.worldbank_document_catalog import harvest
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--config',required=True,type=Path);ap.add_argument('--run-id',required=True);a=ap.parse_args();print(json.dumps(harvest(ROOT,a.config,a.run_id),ensure_ascii=False,indent=2))
