"""Normalize one acquired AGROVOC CORE archive and publish a typed manifest."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.vocabulary_assets import build_graph,query_labels

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path)
    ap.add_argument('--run-id')
    ap.add_argument('--query')
    ap.add_argument('--language',default='en')
    ap.add_argument('--database',type=Path)
    ap.add_argument('--review',type=Path,help='Explicit SHA-bound per-language scoped lookup review')
    args=ap.parse_args()
    if args.query:
        if not args.review:ap.error('--query requires --review')
        print(json.dumps(query_labels(args.database,args.query,args.language,review=json.loads(args.review.read_text())),ensure_ascii=False,indent=2))
    else:
        directory=ROOT/'data/interim'/args.run_id
        with lease(directory/'_worker.lock'):
            result=build_graph(args.input,ROOT/'data/processed/vocabulary'/args.run_id/'graph.sqlite',
                expanded_max=8*2**30,reserve_bytes=100*2**30,
                progress=lambda payload:atomic_json(directory/'_status.json',payload))
            result['source_path']=str(args.input.resolve().relative_to(ROOT))
            result['database']=str(Path(result['database']).relative_to(ROOT))
            result['run_id']=args.run_id
            atomic_json(ROOT/'data/manifests'/args.run_id/'consumption.json',result)
            atomic_json(directory/'_status.json',result)
            print(json.dumps(result,ensure_ascii=False,indent=2))
