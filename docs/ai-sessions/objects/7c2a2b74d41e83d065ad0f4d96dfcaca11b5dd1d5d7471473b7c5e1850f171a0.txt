"""Audit the independent grounded training contract without calling a teacher."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.evaluation_reservations import audit_training
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]))
    for k in ('samples','evidence','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--excluded-families',help='Optional additional family exclusions; cannot replace canonical active reservations')
    a=p.parse_args()
    import json
    print(json.dumps(audit_training(a.root,a.samples,a.evidence,a.output,a.excluded_families)))
