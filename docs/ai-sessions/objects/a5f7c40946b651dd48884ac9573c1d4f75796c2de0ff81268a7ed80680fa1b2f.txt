"""Lossless MediaWiki current-export agriculture selection; no fixed dates.

Outputs are derived local views, never new independent original documents.
Wikitext tables/templates/negation stay intact. A zero-result run fails visibly.
SQL diagnostics inspect CREATE columns and extended INSERTs without execution.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.data_pipeline.mediawiki import agricultural_pages,sql_rows
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.data_pipeline.contract import file_hash


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,required=True)
    ap.add_argument('--language',choices=['zh','en'],default='zh')
    ap.add_argument('--config',type=Path,default=ROOT/'configs/data-full-unification.json')
    ap.add_argument('--output',type=Path)
    ap.add_argument('--sql-table')
    args=ap.parse_args()
    if args.sql_table:
        count=sum(1 for _ in sql_rows(args.input,args.sql_table))
        print(json.dumps({'sql_rows':count,'table':args.sql_table}))
        return 0
    if not args.output or not args.output.resolve().is_relative_to((ROOT/'data/processed').resolve()):
        ap.error('--output must be a derived path under data/processed/')
    if args.output.exists():
        raise FileExistsError('Derived snapshot exists; choose a new output path')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    cfg=json.loads(args.config.read_text());counts={}
    part=args.output.with_name(args.output.name+'.partial')
    with part.open('w',encoding='utf-8',newline='\n') as f:
        for record in agricultural_pages(args.input,cfg,args.language,counts):
            f.write(json.dumps(record,ensure_ascii=False)+'\n')
    atomic_json(args.output.with_suffix('.counts.json'),dict(counts,input_sha256=file_hash(args.input),
        selection_quality='uncalibrated',rendered_plaintext=False))
    if not counts.get('domain_candidates'):
        raise ValueError('zero agricultural candidates; output not published')
    part.replace(args.output)
    print(json.dumps(counts))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
