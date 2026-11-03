"""Inventory every current selected parent role without granting R1 quality."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.evidence_roles import audit

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--run-id',required=True);a=p.parse_args()
    print(json.dumps(audit(a.root,a.run_id),ensure_ascii=False))
