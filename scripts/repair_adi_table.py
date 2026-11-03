"""Recover a versioned ADI candidate table from the frozen PDF; keep old bytes."""
import argparse
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.adi_repair import recover
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('pdf','output','sha256'):p.add_argument('--'+k,required=True)
    a=p.parse_args();print(json.dumps(recover(a.pdf,a.output,a.sha256),ensure_ascii=False))
