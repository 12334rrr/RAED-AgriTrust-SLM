"""Independently audit a completed canonical index and save a fresh report."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.canonical_audit import audit
from raed_agritrust.data_pipeline.inventory import atomic_json

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',required=True,type=Path)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--output',required=True,type=Path)
    args=ap.parse_args();output=args.output.resolve()
    if not output.is_relative_to(ROOT/'docs/research') or output.exists():
        ap.error('use a fresh output under docs/research')
    result=audit(ROOT,args.config,args.run_id);atomic_json(output,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
