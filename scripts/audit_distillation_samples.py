"""Audit the independent grounded training contract without calling a teacher."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.distillation_contract import audit_jsonl
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('samples','evidence','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--excluded-families',help='JSON file containing a list of frozen evaluation families')
    a=p.parse_args()
    import json
    excluded=json.loads(Path(a.excluded_families).read_text()) if a.excluded_families else ()
    print(json.dumps(audit_jsonl(a.samples,a.evidence,a.output,excluded)))
