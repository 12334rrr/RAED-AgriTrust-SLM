"""Query frozen original-evidence candidates; no raw/quarantined-source bypass."""
from pathlib import Path
import argparse,json,sys

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'src'))
from raed_agritrust.evidence_roles import active_role_view
from raed_agritrust.topic_view import active_topic_view
from raed_agritrust.source_integrity import active_integrity_view
from raed_agritrust.source_math import active_math_view


def load_docs():
    """Retired raw-loader compatibility: raw files never become search grants."""
    return []


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('query',nargs='?',default='玉米的主要病虫害有哪些')
    p.add_argument('--top-k',type=int,choices=range(1,65),default=5)
    p.add_argument('--scope',choices=['math_safe_candidate','math_review','agri_candidate','integrity_review','topic_review','original_evidence','ordinary_qa','web_discovery','other_review'],default='math_safe_candidate')
    a=p.parse_args()
    factory=active_integrity_view if a.scope in ('agri_candidate','integrity_review') else active_topic_view if a.scope=='topic_review' else active_role_view
    try:view=active_math_view(REPO,'agri_candidate' if a.scope=='math_safe_candidate' else 'math_review') if a.scope in ('math_safe_candidate','math_review') else factory(REPO,a.scope)
    except (ValueError,OSError,KeyError,StopIteration) as exc:
        print(json.dumps(dict(status='not_ready',reason=str(exc),formal_R1=0,scope=a.scope),ensure_ascii=False));return 2
    try:
        result=dict(status='ready',run_id=view.m['output_id'],scope=a.scope,scope_candidates=view.n,source_role_candidates=getattr(view,'source_role_n',view.n),
                    query=a.query,results=view.search(a.query,a.top_k),formal_R1=0,
                    warning='Unqualified evidence candidates. The math_safe_candidate default additionally excludes original-JATS math-risk windows before scoring and context. Historical scopes remain explicit. Unflagged is not factual, mathematical, agronomic applicability, independent Hit@5 or expert acceptance; no train/teacher grant.')
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    finally:view.close()


if __name__=='__main__':raise SystemExit(main())
