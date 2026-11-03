"""Freeze constructed consultation candidates; never invent gold judgments."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.consultation_queries import freeze
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--draft',required=True);p.add_argument('--run-id',required=True);p.add_argument('--plan',default='configs/retrieval-annotation-v1.json');a=p.parse_args();print(json.dumps(freeze(a.root,a.draft,a.run_id,a.plan),ensure_ascii=False))
