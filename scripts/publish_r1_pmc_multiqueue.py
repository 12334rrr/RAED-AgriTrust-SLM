"""Publish a single searchable R1 reference from disjoint, audited PMC queues."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import time

import publish_r1_pmc_combined as previous
import publish_r1_reviewed_reference as baseline_publisher
import run_r1_pmc_source_review as review

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import build_sharded_index
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

ROOT, OUTPUT = previous.ROOT, previous.OUTPUT
QUEUES = review.BASE / 'codex-knowledge-review'
INVENTORY = review.BASE / 'r1-source-inventory'
VERSION = 'r1-multi-queue-original-reference-v2'
QUEUE_PATTERN = r'r1-pmc-review-w(\d{3})-w(\d{3})'


def queue_ranges(names, through_wave):
    ranges = {}
    covered = set()
    for name in names:
        match = re.fullmatch(QUEUE_PATTERN, name)
        if not match:
            raise ValueError('invalid PMC review queue name')
        first, last = map(int, match.groups())
        waves = set(range(first, last + 1))
        if not 1 <= first <= last <= through_wave or covered.intersection(waves):
            raise ValueError('PMC review queues overlap or extend beyond the frozen audit')
        ranges[name] = (first, last)
        covered.update(waves)
    return ranges


def queue_rows(queue, interval, refs, positives):
    out = QUEUES / queue
    freeze = review.read(out / 'inputs.json')
    first, last = interval
    if (freeze['first'], freeze['last']) != interval:
        raise ValueError('PMC queue member interval differs from its frozen input')
    with closing(review.open_readonly(out / 'jobs.sqlite')) as db:
        db.execute('BEGIN')
        expected_origins = {f'pmc-{wave:03d}-candidates' for wave in range(first, last + 1)}
        if {origin for origin, in db.execute('SELECT origin FROM sources')} != expected_origins:
            raise ValueError('PMC queue does not match its frozen source waves')
        positives[queue], = db.execute('SELECT count(*) FROM jobs WHERE state=?', (review.SUPPORTED,)).fetchone()
        original = previous.QUEUE
        previous.QUEUE = out
        try:
            # The frozen single-queue reader checks raw rows and replays both model receipts.
            yield from previous.reviewed_rows(db, refs)
        finally:
            previous.QUEUE = original


def build(out, baseline, inventory, names):
    refs = [binding(ROOT, Path(module.__file__)) for module in (previous, baseline_publisher, review)]
    refs.append(binding(ROOT, Path(__file__)))
    previous.outputs(baseline / 'manifest.json', refs)
    previous.outputs(inventory / 'manifest.json', refs)
    base_report = review.read(baseline / 'report.json')
    scope = review.read(inventory / 'report.json')['through_pmc_wave']
    if base_report['audited_through_wave'] > scope:
        raise ValueError('inventory predates the baseline split audit')
    ranges = queue_ranges(names, scope)
    rows, seen, counts, excluded_counts, reasons = {}, set(), {}, Counter(), Counter()
    corpus = out / 'references.jsonl'
    with (closing(review.open_readonly(inventory / 'inventory.sqlite')) as audit,
          corpus.open('w', encoding='utf-8') as content,
          (out / 'excluded.jsonl').open('w', encoding='utf-8') as quarantine):

        def keep(origin, record):
            cid = record['chunk_id']
            exact = text_hash(' '.join(normalize(record['text']).split()))
            decision = audit.execute('SELECT disposition,family,exact,license FROM items WHERE origin=? AND chunk=?',
                                     (origin, cid)).fetchone()
            if (not decision or decision[1:] != (record['source_family'], exact, record['license'])
                    or record['split'] != 'train' or not record.get('rights_decision_ref')
                    or text_hash(record['text']) != record['text_sha256']):
                raise ValueError('current inventory does not authenticate original evidence')
            reason = decision[0] if decision[0] != previous.CLEAR else None
            if reason is None and (cid in rows or exact in seen):
                reason = 'duplicate_combined_reference'
            if reason:
                excluded_counts[origin] += 1
                reasons[reason] += 1
                quarantine.write(json.dumps(dict(chunk_id=cid, origin=origin, reason=reason)) + '\n')
                return
            rows[cid] = record
            seen.add(exact)
            content.write(json.dumps(record, ensure_ascii=False) + '\n')

        with (baseline / 'references.jsonl').open(encoding='utf-8') as stream:
            baseline_count = 0
            for record in map(json.loads, stream):
                keep('baseline', record)
                baseline_count += 1
        for name, interval in ranges.items():
            observed = 0
            for origin, record in queue_rows(name, interval, refs, counts):
                keep(origin, record)
                observed += 1
            if counts[name] != observed:
                raise ValueError('successful review rows are missing source evidence')
    excluded = sum(excluded_counts.values())
    if baseline_count != base_report['references'] or baseline_count + sum(counts.values()) != len(rows) + excluded:
        raise ValueError('combined reference coverage differs from source and review counts')
    shards = max(4, min(48, (len(rows) + 19_999) // 20_000))
    build_sharded_index(corpus, out / 'index', corpus_sha256=binding(ROOT, corpus)['sha256'], n_shards=shards)
    probes = baseline_publisher.verify_index(out, rows)
    report = dict(version=VERSION, at=now(), baseline_snapshot=baseline.name, inventory_snapshot=inventory.name,
                  references=len(rows), model_positive_input=base_report['model_positive_input'],
                  expanded_model_positive_input=sum(counts.values()), queue_model_positive_inputs=counts,
                  kept_expansion=sum(counts.values()) - excluded + excluded_counts['baseline'],
                  audited_through_wave=scope, source_families=len({row['source_family'] for row in rows.values()}),
                  excluded=excluded, exclusion_reasons=reasons, lookup_probe_hit_counts=probes,
                  physical_index_membership_verified=True, all_rows_loaded=True, formal_R1_qualified=0,
                  scope='Local research reference with receipt-verified original source evidence')
    atomic_json(out / 'report.json', report)
    products = (corpus, out / 'excluded.jsonl', out / 'report.json', *sorted((out / 'index').iterdir()))
    atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                outputs=[binding(ROOT, path) for path in products]))
    return report


def register(out, report):
    ref = binding(ROOT, out / 'manifest.json')
    state = PipelineState(baseline_publisher.PIPELINE)
    try:
        with state.db:
            state.db.execute('BEGIN IMMEDIATE')
            latest, inventory = (json.loads(state.db.execute('SELECT details FROM stages WHERE id=?',
                                                            (key,)).fetchone()[0])
                                 for key in ('r1_release', 'existing_inventory'))
            active = latest.get('summary', {})
            baseline = active.get('baseline_snapshot') or Path(latest.get('manifest', {}).get('path', '')).parent.name
            source = Path(inventory.get('manifest', {}).get('path', '')).parent.name
            prior = active.get('queue_model_positive_inputs',
                               {previous.QUEUE.name: active.get('expanded_model_positive_input', 0)})
            current = (baseline == report['baseline_snapshot'] and source == report['inventory_snapshot']
                       and active.get('audited_through_wave', 0) <= report['audited_through_wave']
                       and all(report['queue_model_positive_inputs'].get(key, 0) >= n for key, n in prior.items()))
            if current:
                state.set('r1_release', 'partial_candidate_release_verified', dict(summary=report, manifest=ref))
    finally:
        state.close()
    atomic_json(out / '_published.json', dict(at=now(), manifest=ref, registered=current))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('snapshot', 'baseline', 'inventory'):
        parser.add_argument('--' + field, required=True)
    parser.add_argument('--queue', action='append', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.snapshot, args.baseline, args.inventory)):
        parser.error('invalid run ID')
    out = OUTPUT / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            previous.outputs(out / 'manifest.json', [])
            report = review.read(out / 'report.json')
        else:
            for directory in (out / 'index', out / 'index.building'):
                if directory.is_dir():
                    work = review.INTERIM / args.snapshot
                    work.mkdir(parents=True, exist_ok=True)
                    directory.rename(work / f'_interrupted-{directory.name}-{time.time_ns()}')
            report = build(out, OUTPUT / args.baseline, INVENTORY / args.inventory, args.queue)
        if ((report['baseline_snapshot'], report['inventory_snapshot']) != (args.baseline, args.inventory)
                or set(report['queue_model_positive_inputs']) != set(args.queue)):
            raise ValueError('immutable reference snapshot has different inputs')
        register(out, report)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
