"""Publish separately labelled R4 model candidates after the frozen split checks."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time

from prepare_r4_general_pool import DIMENSIONS, ROOT, read_jsonl
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import normalize, question_key, row_hash, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState
from run_codex_r4_general import verified_items

VERSION = 'r4-model-candidate-bundle-v1'
HSE = ROOT / 'data/eval/codex-pesticide-snapshots/codex-pesticide-20261117-01-s004'
AUDIT = ROOT / 'data/interim/preparation-leakage-20261118-02'
EXCLUSIONS = ROOT / 'data/processed/preparation-split-exclusions/preparation-leakage-20261118-02'
PIPELINE = ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_pipeline.sqlite'


def validate_record(row):
    if (row['split'] != 'test' or row['formal_R4_qualified'] is not False
            or not row['context'].strip() or not question_key(row['question'])
            or row['row_sha256'] != row_hash(row)):
        raise ValueError('retained R4 item differs from its evidence or eligibility')
    expected = row['dimensions'] if row['pesticide_safety'] else row['labels']
    if not set(expected) & set(DIMENSIONS):
        raise ValueError('evaluation dimension missing')
    points = row['answer_points'] if row['pesticide_safety'] else row['model_reference_evidence']
    for point in points:
        start, end = point['start'], point['end']
        if not 0 <= start < end <= len(row['context']) or row['context'][start:end] != point['quote']:
            raise ValueError('reference point differs from original context')
    return expected


def check_disposition(database, row):
    if row['pesticide_safety']:
        origin, key = 'r4-pesticide', row['item_id']
    else:
        origin = 'r4-span' if row['source_origin'] == 'legacy' else row['source_origin'] + '-quarantine'
        key = row['prior_item_id'] if origin == 'r4-span' else row['source_chunk_id']
    exact = text_hash(' '.join(normalize(row['context']).split()))
    matches = database.execute('''
        SELECT family,split,exact,verdict FROM release_keys WHERE origin=? AND item=?''', (origin, key)).fetchall()
    if len(matches) != 1 or matches[0][:3] != (row['source_family'], 'test', exact):
        raise ValueError('missing or ambiguous original evidence in split audit')
    return matches[0][3]


def build(worker, out):
    audit_manifest = AUDIT / '_manifest.json'
    files = [HSE / 'manifest.json', audit_manifest, EXCLUSIONS / 'manifest.json', worker / 'inputs.json', Path(__file__)]
    refs = [binding(ROOT, file) for file in files]
    refs.extend(json.loads(files[0].read_text())['outputs'])
    refs.extend(json.loads(audit_manifest.read_text())['outputs'])
    refs.extend(json.loads(files[2].read_text())['outputs'])
    frozen = json.loads((worker / 'inputs.json').read_text())
    for ref in refs + frozen['refs']:
        verify_binding(ROOT, ref)
    pool = ROOT / frozen['pool']
    sources = list(read_jsonl(pool / 'sources.jsonl'))
    old_questions = {question_key(row['question']) for name in frozen['question_inputs'][:2]
                     for row in read_jsonl(ROOT / name)}
    decisions, dimensions, families, products = Counter(), Counter(), set(), Counter()
    hse = list(read_jsonl(HSE / 'items.jsonl'))
    review_database = worker / 'reviews.sqlite'
    audit_database = AUDIT / '_audit.sqlite'
    with closing(sqlite3.connect(review_database.as_uri() + '?mode=ro', uri=True)) as reviews:
        reviews.execute('BEGIN')
        ordinary = list(verified_items(worker, reviews, sources, frozen['model']))
        worker_input_count = reviews.execute('SELECT count(*) FROM results').fetchone()[0]
    # Preserve receipt/reference provenance in a frozen local checkpoint. The
    # journal and mutable reviews.sqlite are deliberately excluded from inputs.
    with (out / 'review-evidence.jsonl').open('w') as stream:
        for row in ordinary:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    for packet in sorted({row['generation']['packet'] for row in ordinary}):
        for stage in ('generate', 'review'):
            receipt_path = worker / 'receipts' / f'{packet}-{stage}.resolved.json'
            receipt = json.loads(receipt_path.read_text())
            refs.extend([binding(ROOT, receipt_path), receipt['receipt'], receipt['result']])
    with closing(sqlite3.connect(audit_database.as_uri() + '?mode=ro', uri=True)) as evidence:
        # Index the small held-out subset in a temporary table. Keep the frozen
        # audit database read-only and avoid full-table scans for each item.
        evidence.execute('CREATE TEMP TABLE release_keys AS '
                         'SELECT o.origin,o.item,o.family,o.split,o.exact,d.verdict '
                         'FROM observations o JOIN disposition d USING(n) '
                         "WHERE o.split='test' AND (o.origin IN ('r4-pesticide','r4-span') "
                         "OR o.origin LIKE 'pmc-%-quarantine')")
        evidence.execute('CREATE INDEX release_key ON release_keys(origin,item)')
        with (out / 'items.jsonl').open('w') as accepted, (out / 'excluded.jsonl').open('w') as excluded:
            for row in hse + ordinary:
                labels = validate_record(row)
                disposition = check_disposition(evidence, row)
                question = question_key(row['question'])
                reason = None
                if disposition != 'no_linked_split_conflict_detected':
                    reason = disposition
                elif question in old_questions:
                    reason = 'duplicate_known_question'
                if reason:
                    decisions[reason] += 1
                    excluded.write(json.dumps(dict(item_id=row['item_id'], reason=reason)) + '\n')
                    continue
                old_questions.add(question)
                product = 'historical_pesticide' if row['pesticide_safety'] else 'ordinary'
                products[product] += 1
                dimensions.update(label for label in labels if label in DIMENSIONS)
                families.add(row['source_family'])
                accepted.write(json.dumps(row, ensure_ascii=False) + '\n')
    identifiers = set()
    for row in read_jsonl(out / 'items.jsonl'):
        validate_record(row)
        if row['item_id'] in identifiers:
            raise ValueError('duplicate candidate id')
        identifiers.add(row['item_id'])
    if len(identifiers) != sum(products.values()) or len(identifiers) + sum(decisions.values()) != len(hse) + len(ordinary):
        raise ValueError('release membership counts differ')
    report = dict(version=VERSION, at=now(), model_candidates=len(identifiers), source_families=len(families),
                  products=products, dimensions=dimensions, excluded=decisions,
                  ordinary_source_inputs_processed=worker_input_count, ordinary_source_inputs_total=len(sources),
                  all_rows_loaded=True, formal_R4_qualified=0, expert_gold_verified=False,
                  scope='Historical UK notice interpretation and ordinary research-evidence evaluation candidates.'
                        ' Split checks cover only the frozen evidence scope, and paraphrase recall is unmeasured.')
    atomic_json(out / 'report.json', report)
    atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                outputs=[binding(ROOT, out / name) for name in ('items.jsonl', 'excluded.jsonl',
                                                               'review-evidence.jsonl', 'report.json')]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker-run', required=True)
    parser.add_argument('--snapshot', required=True)
    parser.add_argument('--wait-terminal', action='store_true')
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.worker_run, args.snapshot)):
        parser.error('invalid run')
    worker = ROOT / 'data/processed/r4-general-model-review' / args.worker_run
    out = ROOT / 'data/eval/r4-model-candidate-bundles' / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('immutable R4 candidate bundle exists')
        while args.wait_terminal and not (worker / 'manifest.json').exists():
            if live_lease(worker / 'worker.lock') is not True:
                raise RuntimeError('R4 review stopped before terminal publication')
            time.sleep(30)
        report = build(worker, out)
        if PIPELINE.exists():
            state = PipelineState(PIPELINE)
            try:
                state.set('r4_release', 'partial_candidate_release_verified', dict(
                    summary=report, manifest=binding(ROOT, out / 'manifest.json')))
            finally:
                state.close()
        print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
