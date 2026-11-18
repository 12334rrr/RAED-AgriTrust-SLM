"""Publish consumable cross-split exclusions from the completed evidence audit."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json


def export(db, out):
    observations = db.execute('SELECT count(*) FROM observations').fetchone()[0]
    joined = db.execute('SELECT count(*) FROM observations JOIN disposition USING(n)').fetchone()[0]
    if observations == 0 or joined != observations:
        raise ValueError('split dispositions do not cover the frozen audit')
    counts = Counter()
    origins = Counter()
    path = out / 'exclusions.jsonl'
    staging = out / 'exclusions.jsonl.partial'
    with staging.open('w') as writer:
        sql = """
            SELECT o.origin,o.item,o.chunk,o.family,o.split,d.cluster,d.verdict
            FROM observations o JOIN disposition d USING(n)
            WHERE d.verdict IN ('quarantine_cross_split_component','quarantine_reserved_family_component')
            ORDER BY o.n
        """
        for origin, item, chunk, family, split, cluster, verdict in db.execute(sql):
            row = dict(origin=origin, item_id=item, chunk_id=chunk, source_family=family,
                       source_split=split, audit_cluster=cluster, disposition=verdict)
            writer.write(json.dumps(row, ensure_ascii=False) + '\n')
            counts[verdict] += 1
            origins[origin] += 1
    observed_counts = Counter()
    with staging.open() as reader:
        for row in map(json.loads, reader):
            observed_counts[row['disposition']] += 1
    if counts != observed_counts:
        raise ValueError('exclusions did not reload intact')
    staging.replace(path)
    return dict(audited=observations, excluded=sum(counts.values()), counts=dict(counts),
                by_origin=dict(origins), remaining_in_frozen_audit=observations - sum(counts.values()),
                all_exclusions_loaded=True, production_membership_changed=False,
                scope='Conflict observations across frozen evidence products. Multiple observations may '
                      'reference the same original chunk. Apply exclusions before any new index or train/test release.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-run', required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.audit_run):
        parser.error('invalid audit run')
    work = ROOT / 'data/interim' / args.audit_run
    manifest = work / '_manifest.json'
    out = ROOT / 'data/processed/preparation-split-exclusions' / args.audit_run
    audit = json.loads(manifest.read_text())
    db_ref = next(ref for ref in audit['outputs'] if Path(ref['path']).name == '_audit.sqlite')
    report_ref = next(ref for ref in audit['outputs'] if Path(ref['path']).name == '_report.json')
    for ref in (db_ref, report_ref):
        verify_binding(ROOT, ref)
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            frozen = json.loads((out / 'manifest.json').read_text())
            for ref in frozen['outputs']:
                verify_binding(ROOT, ref)
            return
        database = ROOT / db_ref['path']
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            report = export(db, out)
        audit_report = json.loads((ROOT / report_ref['path']).read_text())
        coverage = sum(audit_report['observations_by_origin'].values())
        counts = {name: n for name, n in audit_report['dispositions'].items() if name.startswith('quarantine_')}
        if report['audited'] != coverage or report['counts'] != counts:
            raise ValueError('exclusion count differs from frozen audit')
        for ref in (db_ref, report_ref):
            verify_binding(ROOT, ref)
        atomic_json(out / 'report.json', report)
        atomic_json(out / 'manifest.json', dict(
            inputs=[binding(ROOT, manifest), db_ref, report_ref, binding(ROOT, Path(__file__))],
            outputs=[binding(ROOT, out / name) for name in ('exclusions.jsonl', 'report.json')]))
        print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
