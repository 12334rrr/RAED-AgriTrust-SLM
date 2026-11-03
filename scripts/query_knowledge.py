"""Query frozen original-evidence candidates; no raw/quarantined-source bypass."""
from pathlib import Path
import argparse,json,sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'src'))
from raed_agritrust.evidence_roles import active_role_view


def load_docs():
    """Retired raw-loader compatibility: raw files never become search grants."""
    return []


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('query',nargs='?',default='玉米的主要病虫害有哪些')
    p.add_argument('--top-k',type=int,choices=range(1,65),default=5)
    p.add_argument('--scope',choices=['original_evidence','ordinary_qa','web_discovery','other_review'],default='original_evidence')
    a=p.parse_args()
    try:view=active_role_view(REPO,a.scope)
    except (ValueError,OSError,KeyError,StopIteration) as exc:
        print(json.dumps(dict(status='not_ready',reason=str(exc),formal_R1=0,scope=a.scope),ensure_ascii=False));return 2
    try:
        result=dict(status='ready',run_id=view.m['output_id'],scope=a.scope,source_role_candidates=view.n,
                    query=a.query,results=view.search(a.query,a.top_k),formal_R1=0,
                    warning='Source-role candidates only. No factual, agronomic applicability, independent Hit@5 or expert acceptance. Ordinary QA is not original authority; no train/teacher grant.')
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    finally:view.close()


if __name__=='__main__':raise SystemExit(main())
