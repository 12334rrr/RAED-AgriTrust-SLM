"""Replay retained R4 candidate evidence against a newer global split audit."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

import publish_r4_model_candidate_bundle as release
from run_retrieval_pmc_expansion import verified_outputs
from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.contract import question_key
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

ROOT = release.ROOT
INTERIM = ROOT / 'data/interim'
OUTPUT = ROOT / 'data/eval/r4-model-candidate-bundles'
BASE = 'r4-pmc-followup-w010-w011'
CLEAR = 'no_linked_split_conflict_detected'


def read(path):
    return json.loads(path.read_text())


def build(out, audit):
    manifest = out / 'manifest.json'
    report_file = out / 'report.json'
    if manifest.is_file():
        verified_outputs(manifest)
        saved = read(report_file)
        if saved['audit'] != audit.name:
            raise ValueError('different audit in finished R4 publication')
        return saved
    base = OUTPUT / BASE
    refs = [*verified_outputs(base / 'manifest.json'), *verified_outputs(audit / '_manifest.json'),
            binding(ROOT, Path(__file__)), binding(ROOT, Path(release.__file__))]
    original = read(base / 'report.json')
    report_source = read(audit / '_report.json')
    if report_source['status'] != 'audit_complete':
        raise ValueError('R4 revalidation needs a completed audit')
    dimensions, products, excluded = Counter(), Counter(), Counter()
    ids, questions, families = set(), set(), set()
    rows = out / 'items.jsonl'
    all_decisions = out / 'split-decisions.jsonl'
    sqlfile = (audit / '_audit.sqlite').as_uri() + '?mode=ro'
    with closing(sqlite3.connect(sqlfile, uri=True)) as db, rows.open('w') as accepted, all_decisions.open('w') as decisions:
        db.executescript("""CREATE TEMP TABLE release_keys AS
            SELECT o.origin,o.item,o.family,o.split,o.exact,d.verdict
            FROM observations o JOIN disposition d USING(n)
            WHERE o.split='test';
            CREATE INDEX release_lookup ON release_keys(origin,item);""")
        for row in release.read_jsonl(base / 'items.jsonl'):
            labels = release.validate_record(row)
            verdict = release.check_disposition(db, row)
            item, key = row['item_id'], question_key(row['question'])
            if item in ids or key in questions:
                raise ValueError('duplicate R4 item or normalized question in frozen parent')
            ids.add(item)
            questions.add(key)
            decisions.write(json.dumps(dict(item_id=item, source_family=row['source_family'], verdict=verdict,
                                           formal_R4_qualified=False)) + '\n')
            if verdict != CLEAR:
                excluded[verdict] += 1
                continue
            families.add(row['source_family'])
            dimensions.update(label for label in labels if label in release.DIMENSIONS)
            products['historical_pesticide' if row['pesticide_safety'] else 'ordinary'] += 1
            accepted.write(json.dumps(row, ensure_ascii=False) + '\n')
    reloaded = {row['item_id'] for row in release.read_jsonl(rows) if release.validate_record(row)}
    ledger_ids = {row['item_id'] for row in release.read_jsonl(all_decisions) if row['verdict'] == CLEAR}
    if (len(ids) != original['model_candidates'] or reloaded != ledger_ids
            or len(reloaded) != sum(products.values()) or len(ids) != len(reloaded) + sum(excluded.values())):
        raise ValueError('R4 evidence and split dispositions do not reconcile')
    report = dict(version='r4-latest-split-revalidation-v1', at=now(), baselined_from=BASE, audit=audit.name,
                  through_wave=report_source['through_pmc_wave'], original_items=len(ids), model_candidates=len(reloaded),
                  products=products, dimensions=dimensions, source_families=len(families), excluded=excluded,
                  all_rows_loaded=True, formal_R4_qualified=0, expert_gold_verified=False,
                  question_paraphrase_recall_measured=False, scope='Historical notices and retained test evidence reclosed on the latest audit.')
    atomic_json(report_file, report)
    atomic_json(manifest, dict(inputs=refs, outputs=[binding(ROOT, p) for p in (rows, all_decisions, report_file)]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', required=True)
    parser.add_argument('--pipeline-run', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', name) for name in (args.audit, args.pipeline_run)):
        parser.error('invalid R4 scope')
    out = OUTPUT / ('r4-split-' + args.audit)
    database = INTERIM / args.pipeline_run / '_pipeline.sqlite'
    if not database.is_file():
        raise FileNotFoundError('whole preparation pipeline missing')
    with lease(out / 'worker.lock'):
        report = build(out, INTERIM / args.audit)
        state = PipelineState(database)
        try:
            stages = {stage['id']: stage for stage in state.snapshot()['stages']}
            old = stages['r4_release']['details'].get('summary', {}).get('through_wave', 0)
            if stages['global_dedup_split']['details'].get('through_wave') == report['through_wave'] and old <= report['through_wave']:
                ref = binding(ROOT, out / 'manifest.json')
                state.set('r4_release', 'partial_candidate_release_verified', dict(summary=report, manifest=ref))
                atomic_json(out / '_registered.json', dict(manifest=ref))
        finally:
            state.close()
        print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
