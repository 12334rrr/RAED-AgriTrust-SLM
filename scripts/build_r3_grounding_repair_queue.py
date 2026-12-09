"""Materialize evidence-backed repair work from two diagnostic review receipts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import run_r3_grounding_spotcheck as diagnostic
from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT, BASE = diagnostic.ROOT, diagnostic.BASE


def issues(item, result):
    if diagnostic.supported(item, result) is None:
        return {'review_output_invalid'}
    flags = set()
    if result['omitted_core_claim']:
        flags.add('claim_inventory_incomplete')
    if not result['decision_supported']:
        flags.add('decision_requires_recheck')
    for claim in result['claims']:
        if claim['verdict'] != 'supported':
            flags.add('annotated_claim_' + claim['verdict'])
    return flags


def build(source, out):
    manifest = source / 'manifest.json'
    frozen = diagnostic.read(manifest)
    refs = [binding(ROOT, Path(__file__)), *diagnostic.r3.frozen_outputs(manifest), *frozen['inputs']]
    for ref in refs:
        verify_binding(ROOT, ref)
    sample = {row['id']: row for row in diagnostic.read(source / 'sample.json')}
    reviewed = diagnostic.read(source / 'partial-results.json')
    if len(reviewed) != len(sample) or set(sample) != {row['id'] for row in reviewed}:
        raise ValueError('incomplete review membership')
    counts, selected = Counter(), 0
    path = out / 'repair-queue.jsonl'
    with path.open('w', encoding='utf-8') as stream:
        for row in reviewed:
            item = sample[row['id']]
            first, second = (issues(item, row[stage]) for stage in ('first', 'second'))
            if not first and not second:
                continue
            selected += 1
            counts.update(first | second)
            stream.write(json.dumps(dict(sample_id=row['id'], decision=item['decision'],
                                    source_family=item['family'], item_sha256=diagnostic.digest(item),
                                    review_packet=row['packet'], both_flagged=sorted(first & second),
                                    one_flagged=sorted(first ^ second), disposition='diagnostic_repair_pending',
                                    formal_R3_qualified=False), ensure_ascii=False) + '\n')
    if sum(1 for _ in diagnostic.r3.read_rows(path)) != selected:
        raise ValueError('repair queue does not reload')
    report = dict(at=now(), audited=len(reviewed), repair_pending=selected,
                  issues_counts_nonexclusive=counts, formal_grounding_rate=None)
    report_path = out / 'report.json'
    atomic_json(report_path, report)
    atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                outputs=[binding(ROOT, p) for p in (path, report_path)]))
    print(json.dumps(report), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diagnostic', required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.diagnostic):
        parser.error('invalid diagnostic run ID')
    source = BASE / 'r3-grounding-diagnostic' / args.diagnostic
    out = BASE / 'r3-grounding-repair' / args.diagnostic
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            diagnostic.r3.frozen_outputs(out / 'manifest.json')
        else:
            build(source, out)


if __name__ == '__main__':
    main()
