"""Combine verified original R1 sources from the baseline and new PMC reviews."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import time

import publish_r1_reviewed_reference as legacy
import run_r1_pmc_source_review as expanded

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import build_sharded_index
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

ROOT = expanded.ROOT
OUTPUT = expanded.BASE / 'r1-reviewed-reference'
QUEUE = expanded.BASE / 'codex-knowledge-review/r1-pmc-review-w001-w011'
VERSION = 'r1-combined-original-reference-v1'
CLEAR = 'semantic_review_pending'


def outputs(manifest, refs):
    refs.append(binding(ROOT, manifest))
    frozen = expanded.read(manifest)['outputs']
    for ref in frozen:
        verify_binding(ROOT, ref)
    refs.extend(frozen)


def reviewed_rows(db, refs):
    freeze = QUEUE / 'inputs.json'
    frozen = expanded.read(freeze)
    refs.append(binding(ROOT, freeze))
    if expanded.membership(db) != frozen['member_sha256']:
        raise ValueError('new reviewer membership does not replay')
    previous = legacy.QUEUE
    legacy.QUEUE = QUEUE
    cache = {}
    try:
        selected = db.execute('''SELECT j.id,j.raw_path,j.offset,j.length,j.line_sha,j.result,
                              j.origin,s.path,a.proof FROM jobs j JOIN sources s USING(origin)
                              JOIN articles a ON a.path=j.raw_path WHERE j.state=? ORDER BY j.id''',
                              (expanded.SUPPORTED,))
        for cid, raw, offset, length, sha, value, origin, source, proof in selected:
            ref = json.loads(proof)
            verify_binding(ROOT, ref)
            refs.append(ref)
            with (ROOT / source).open('rb') as stream:
                row = expanded.source_row(stream, cid, offset, length, sha)
            record = row['record']
            if record['upstream_locator']['path'] != raw or record['source_hash'] != ref['sha256']:
                raise ValueError('review no longer points to the admitted original article')
            result = json.loads(value)
            legacy.replay(record, result, refs, cache)
            yield origin, dict(record, research_review=result, formal_R1_qualified=False,
                               intended_use='local_research_reference')
    finally:
        legacy.QUEUE = previous


def build(out, baseline, inventory):
    refs = [binding(ROOT, Path(__file__)), binding(ROOT, Path(legacy.__file__))]
    outputs(baseline / 'manifest.json', refs)
    outputs(inventory / 'manifest.json', refs)
    base_report = expanded.read(baseline / 'report.json')
    audit_report = expanded.read(inventory / 'report.json')
    rows, exclusions, reasons, seen = {}, Counter(), Counter(), set()
    with (
        closing(expanded.open_readonly(inventory / 'inventory.sqlite')) as audit,
        closing(expanded.open_readonly(QUEUE / 'jobs.sqlite')) as queue,
        (out / 'references.jsonl').open('w') as content,
        (out / 'excluded.jsonl').open('w') as excluded,
    ):
        queue.execute('BEGIN')
        positives = queue.execute('SELECT count(*) FROM jobs WHERE state=?',
                                  (expanded.SUPPORTED,)).fetchone()[0]
        base_rows = 0

        def keep(origin, record):
            cid = record['chunk_id']
            exact = text_hash(' '.join(normalize(record['text']).split()))
            decision = audit.execute('SELECT disposition,family,exact FROM items WHERE origin=? AND chunk=?',
                                     (origin, cid)).fetchone()
            if (not decision or decision[1:] != (record['source_family'], exact)
                    or text_hash(record['text']) != record['text_sha256'] or record['split'] != 'train'):
                raise ValueError('source inventory does not authenticate a reviewed item')
            if decision[0] != CLEAR or cid in rows or exact in seen:
                reason = decision[0] if decision[0] != CLEAR else 'duplicate_combined_reference'
                exclusions[origin] += 1
                reasons[reason] += 1
                excluded.write(json.dumps(dict(chunk_id=cid, origin=origin, reason=reason)) + '\n')
                return
            rows[cid] = record
            seen.add(exact)
            content.write(json.dumps(record, ensure_ascii=False) + '\n')

        with (baseline / 'references.jsonl').open() as source:
            for value in map(json.loads, source):
                keep('baseline', value)
                base_rows += 1
        for origin, record in reviewed_rows(queue, refs):
            keep(origin, record)
    if base_rows != base_report['references'] or base_rows + positives != len(rows) + sum(exclusions.values()):
        raise ValueError('combined reviewed records are incompletely attributed')
    corpus = out / 'references.jsonl'
    build_sharded_index(corpus, out / 'index', corpus_sha256=binding(ROOT, corpus)['sha256'], n_shards=4)
    probes = legacy.verify_index(out, rows)
    summary = dict(version=VERSION, at=now(), baseline_snapshot=baseline.name, references=len(rows),
                   model_positive_input=base_report['model_positive_input'], expanded_model_positive_input=positives,
                   kept_expansion=positives - sum(n for origin, n in exclusions.items() if origin != 'baseline'),
                   audited_through_wave=audit_report['through_pmc_wave'],
                   source_families=len({row['source_family'] for row in rows.values()}),
                   excluded=sum(exclusions.values()), exclusion_reasons=reasons,
                   physical_index_membership_verified=True, lookup_probe_hit_counts=probes,
                   all_rows_loaded=True, formal_R1_qualified=0, scope='Local research reference')
    atomic_json(out / 'report.json', summary)
    atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                outputs=[binding(ROOT, path) for path in (
                         corpus, out / 'excluded.jsonl', out / 'report.json', *sorted((out / 'index').iterdir()))]))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('snapshot', 'baseline', 'inventory'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in
               (args.snapshot, args.baseline, args.inventory)):
        parser.error('invalid snapshot')
    out = OUTPUT / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            outputs(out / 'manifest.json', [])
            report = expanded.read(out / 'report.json')
        else:
            prior = expanded.INTERIM / args.snapshot
            for directory in (out / 'index', out / 'index.building'):
                if directory.is_dir():
                    prior.mkdir(parents=True, exist_ok=True)
                    directory.rename(prior / f'_interrupted-{directory.name}-{time.time_ns()}')
            report = build(out, OUTPUT / args.baseline, expanded.BASE / 'r1-source-inventory' / args.inventory)
        state = PipelineState(legacy.PIPELINE)
        try:
            state.db.execute('BEGIN IMMEDIATE')
            latest = json.loads(state.db.execute(
                "SELECT details FROM stages WHERE id='r1_release'").fetchone()[0])
            active = latest.get('summary', {})
            current = active.get('baseline_snapshot') or Path(latest.get('manifest', {}).get('path', '')).parent.name
            if (current == args.baseline
                    and active.get('audited_through_wave', 0) <= report['audited_through_wave']
                    and active.get('expanded_model_positive_input', 0) <= report['expanded_model_positive_input']):
                state.set('r1_release', 'partial_candidate_release_verified', dict(
                    summary=report, manifest=binding(ROOT, out / 'manifest.json')))
        finally:
            state.close()
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
