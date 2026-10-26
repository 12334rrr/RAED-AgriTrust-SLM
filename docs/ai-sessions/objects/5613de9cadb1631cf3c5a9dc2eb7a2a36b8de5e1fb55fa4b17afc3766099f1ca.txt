"""Return one complete local PDF page with checked hashes and source matrices."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.pdf_page_view import page_view

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--manifest',required=True)
    ap.add_argument('--pdf-id',required=True);ap.add_argument('--page',type=int,required=True)
    args=ap.parse_args()
    print(json.dumps(page_view(ROOT,args.manifest,args.pdf_id,args.page),ensure_ascii=False,indent=2))
