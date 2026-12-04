"""Extend a frozen global split graph with newly screened ordinary PMC waves."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
import sqlite3

import audit_preparation_leakage as audit
from extend_agris_pmc_split_audit import clone_database, compare_added
from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT = audit.ROOT
INTERIM = ROOT / 'data/interim'


def read(path):
    return json.loads(path.read_text())


def added_sources(previous, current):
    indexed = {s['origin']: s for s in current['sources']}
    old_origins = {s['origin'] for s in previous['sources']}
    first, last = previous['last_wave'] + 1, current['last_wave']
    expected = {f'pmc-{w:03d}-{bucket}' for w in range(first, last + 1)
                for bucket in ('candidates', 'quarantine')}
    if (not expected or len(indexed) != len(current['sources'])
            or set(indexed) - old_origins != expected
            or any(indexed.get(s['origin']) != s for s in previous['sources'])
            or current['reserved'] != previous['reserved']
            or current['pesticide_snapshot'] != previous['pesticide_snapshot']):
        raise ValueError('parent source and reservation scope is not an exact subset')
    return [s for s in current['sources'] if s['origin'] in expected]


def extend(work, parent, last, pesticide):
    manifest = parent / '_manifest.json'
    database = audit.manifest_file(manifest, '_audit.sqlite')
    parent_report = audit.manifest_file(manifest, '_report.json')
    report = read(ROOT / parent_report['path'])
    old_scope = parent / '_inputs.json'
    previous = read(old_scope)
    if report['status'] != 'audit_complete' or report['through_pmc_wave'] != previous['last_wave']:
        raise ValueError('parent is not a completed split audit')
    previous_refs = read(manifest)['inputs']
    if any(s['file'] not in previous_refs or ('sidecar' in s and s['sidecar'] not in previous_refs)
           for s in previous['sources']):
        raise ValueError('parent source plan differs from its manifest')
    current = audit.freeze_inputs(work / '_inputs.json', last, pesticide)
    new_sources = added_sources(previous, current)
    refs = [*current['inputs'], *(s['file'] for s in current['sources']),
            *(s['sidecar'] for s in current['sources'] if 'sidecar' in s),
            binding(ROOT, manifest), binding(ROOT, old_scope), database, parent_report,
            binding(ROOT, Path(__file__)), binding(ROOT, Path(clone_database.__code__.co_filename))]
    ledger = work / '_advance-inputs.json'
    payload = dict(parent=parent.name, inputs=refs, added=[s['origin'] for s in new_sources])
    if ledger.is_file() and read(ledger) != payload:
        raise ValueError('resume changed the frozen extension inputs')
    if not ledger.is_file():
        atomic_json(ledger, payload)
    for ref in refs:
        verify_binding(ROOT, ref)

    def progress(status, **details):
        if shutil.disk_usage(ROOT).free < 20 * 2**30:
            raise OSError('minimum audit disk reserve reached')
        atomic_json(work / '_status.json', dict(at=now(), status=status, parent=parent.name, **details))

    source_db = ROOT / database['path']
    with closing(sqlite3.connect(source_db.as_uri() + '?mode=ro', uri=True)) as source:
        cutoff, = source.execute('SELECT max(n) FROM observations').fetchone()
    target = work / '_audit.sqlite'
    clone_database(source_db, target, database['sha256'])
    with closing(sqlite3.connect(target)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        for source in new_sources:
            audit.ingest(db, source, set(current['reserved']), progress)
        progress('comparing_new_lexical_neighbors')
        compare_added(db, cutoff)
        progress('closing_source_and_split_components')
        outcomes = audit.disposition(db)
        counts = dict(db.execute('SELECT origin,rows FROM checkpoints'))
        if any(counts[k] != v for k, v in report['observations_by_origin'].items()):
            raise ValueError('parent observation membership changed')
        summary = dict(version=audit.VERSION, status='audit_complete', through_pmc_wave=last,
                       parent=parent.name, observations_by_origin=counts, dispositions=outcomes,
                       lexical_edges=db.execute('SELECT count(*) FROM edges').fetchone()[0],
                       exact_texts=db.execute('SELECT count(DISTINCT exact) FROM observations').fetchone()[0],
                       scope=report['scope'], r1_formal_qualification_granted=False)
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    for ref in refs:
        verify_binding(ROOT, ref)
    atomic_json(work / '_report.json', summary)
    atomic_json(work / '_manifest.json', dict(inputs=refs, outputs=[binding(ROOT, p) for p in
                (target, work / '_report.json')]))
    progress('audit_complete', dispositions=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--parent', required=True)
    parser.add_argument('--last-wave', required=True, type=int)
    parser.add_argument('--pesticide-snapshot', required=True)
    args = parser.parse_args()
    if (not all(re.fullmatch('[a-z0-9-]{3,90}', name)
                for name in (args.run_id, args.parent, args.pesticide_snapshot))
            or args.run_id == args.parent or not 1 <= args.last_wave <= 145):
        parser.error('invalid graph scope')
    work = INTERIM / args.run_id
    with lease(work / '_worker.lock'):
        if not (work / '_manifest.json').is_file():
            extend(work, INTERIM / args.parent, args.last_wave, args.pesticide_snapshot)


if __name__ == '__main__':
    main()
