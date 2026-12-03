"""Screen AGRIS-linked PMC originals and extend a frozen global split graph."""
import argparse
from collections import Counter
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import zlib

import audit_preparation_leakage as audit
import publish_preparation_split_exclusions as exclusions
import screen_pmc_continuation as screen

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT = audit.ROOT
INTERIM = ROOT / 'data/interim'
SCREENS = ROOT / 'data/processed/pmc-continuation-screen'
CLEAR = 'no_linked_split_conflict_detected'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def source_files(work, batches):
    sources, refs = [], []
    for batch in batches:
        parent = INTERIM / batch / '_manifest.json'
        outputs = read(parent)['outputs']
        licensed = ROOT / 'data/manifests' / (batch + '-licensed-index') / 'consumption.json'
        refs.append(binding(ROOT, parent))
        if not licensed.is_file():
            if read(parent)['local_research_index_candidates']:
                raise ValueError('verified batch lacks its licensed product')
            continue
        source = next(ref for ref in outputs if ROOT / ref['path'] == licensed)
        verify_binding(ROOT, source)
        release = SCREENS / (batch + '-screen')
        manifest = release / 'manifest.json'
        if not manifest.is_file():
            with lease(INTERIM / batch / '_screen.lock'):
                if not manifest.is_file():
                    if release.exists():
                        release.rename(work / f'_interrupted-screen-{batch}-{time.time_ns()}')
                    screen.screen(release.name, licensed.parent.name)
        refs.extend([source, binding(ROOT, manifest)])
        for kind in ('candidates', 'quarantine'):
            ref = audit.manifest_file(manifest, kind + '.jsonl')
            sources.append(dict(origin=f'{batch}-{kind}', file=ref, shape='nested'))
    return sources, refs


def compare_added(db, cutoff):
    """Reuse frozen edges and inspect every lexical pair touching a new row."""
    keys = set()
    for signature, in db.execute('SELECT signature FROM observations WHERE n>? AND signature IS NOT NULL', (cutoff,)):
        value = int.from_bytes(signature, 'big')
        keys.update((band, audit.band_value(value, band)) for band in range(4))

    @lru_cache(maxsize=4096)
    def features(item):
        tokens, protected = db.execute('SELECT token_data,protected FROM observations WHERE n=?', (item,)).fetchone()
        return audit.shingles(json.loads(zlib.decompress(tokens)), 3), protected

    for band, key in sorted(keys):
        bucket = [(item, int.from_bytes(sig, 'big')) for item, sig in db.execute('''SELECT o.n,o.signature
            FROM bands b JOIN observations o ON o.n=b.n WHERE b.band=? AND b.key=? ORDER BY o.n''', (band, key))]
        for left, right, distance in audit.band_pairs(bucket, band):
            if right <= cutoff:
                continue
            a, a_protected = features(left)
            b, b_protected = features(right)
            overlap = len(a & b)
            total = len(a) + len(b) - overlap
            if overlap * 100 >= total * 90:
                db.execute('INSERT OR IGNORE INTO edges VALUES(?,?,?,?,?,?)',
                           (left, right, distance, overlap, total, int(a_protected != b_protected)))
    db.commit()


def clone_database(source, destination, expected):
    if destination.is_file():
        return
    part = destination.with_suffix('.partial')
    if sys.platform == 'darwin':
        subprocess.run(['/bin/cp', '-c', str(source), str(part)], check=True)
    else:
        shutil.copyfile(source, part)
    if binding(ROOT, part)['sha256'] != expected:
        raise ValueError('copied split graph bytes differ from frozen parent')
    part.replace(destination)


def audit_extension(work, parent, batches):
    manifest = parent / '_manifest.json'
    db_ref = audit.manifest_file(manifest, '_audit.sqlite')
    frozen_parent = ROOT / db_ref['path']
    refs = [binding(ROOT, p) for p in (Path(__file__), Path(audit.__file__), Path(exclusions.__file__), manifest)]
    refs.append(db_ref)
    sources, source_refs = source_files(work, batches)
    refs.extend(source_refs)
    reserved, reserved_refs = audit.load_active(ROOT)
    refs.extend(reserved_refs)
    refs.extend(s['file'] for s in sources)
    inputs = dict(audit=parent.name, batches=batches, sources=sources, inputs=refs, reserved=sorted(reserved))
    frozen = work / '_inputs.json'
    if frozen.is_file() and read(frozen) != inputs:
        raise ValueError('scope of interrupted audit changed')
    if not frozen.is_file():
        atomic_json(frozen, inputs)
    for ref in refs:
        verify_binding(ROOT, ref)

    def progress(status, **details):
        if shutil.disk_usage(ROOT).free < 20 * 2**30:
            raise OSError('minimum disk reserve reached')
        atomic_json(work / '_status.json', dict(at=now(), status=status, **details))

    with closing(sqlite3.connect(frozen_parent.as_uri() + '?mode=ro', uri=True)) as base:
        cutoff, = base.execute('SELECT max(n) FROM observations').fetchone()
    db_path = work / '_audit.sqlite'
    clone_database(frozen_parent, db_path, db_ref['sha256'])
    with closing(sqlite3.connect(db_path, timeout=30)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        # An evaluation reservation may have been added since the base audit.
        db.execute('CREATE TEMP TABLE current_reserved(family TEXT PRIMARY KEY)')
        db.executemany('INSERT INTO current_reserved VALUES(?)', ((family,) for family in reserved))
        db.execute('UPDATE observations SET reserved=1 WHERE reserved=0 AND family IN (SELECT family FROM current_reserved)')
        db.commit()
        for source in sources:
            audit.ingest(db, source, reserved, progress)
        progress('comparing_new_lexical_neighbors')
        compare_added(db, cutoff)
        progress('closing_all_source_and_split_components')
        outcomes = audit.disposition(db)
        accepted = Counter()
        quarantine = Counter()
        new_rows = work / 'agris-split-decisions.jsonl'
        with new_rows.open('w', encoding='utf-8') as stream:
            for origin, chunk, family, split, verdict in db.execute('''SELECT o.origin,o.chunk,o.family,o.split,d.verdict
                    FROM observations o JOIN disposition d USING(n) WHERE n>? ORDER BY n''', (cutoff,)):
                passed = origin.endswith('-candidates') and split == 'train' and verdict == CLEAR
                (accepted if passed else quarantine)[origin] += 1
                stream.write(json.dumps(dict(origin=origin, chunk_id=chunk, family=family, split=split,
                                             split_disposition=verdict, screen_and_split_candidate=passed)) + '\n')
        count = db.execute('SELECT count(*) FROM observations WHERE n>?', (cutoff,)).fetchone()[0]
        exclusion_report = exclusions.export(db, work)
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    with new_rows.open(encoding='utf-8') as stream:
        if sum(1 for line in stream if isinstance(json.loads(line)['screen_and_split_candidate'], bool)) != count:
            raise ValueError('new split decisions did not reload intact')
    report = dict(at=now(), parent=parent.name, batches=batches, observations=count,
                  screen_and_split_candidates=sum(accepted.values()), remaining_or_quarantined=sum(quarantine.values()),
                  by_source=dict(accepted), dispositions=outcomes, global_exclusions=exclusion_report,
                  formal_R1_qualified=0, all_rows_loaded=True,
                  scope='Original lexical and split rules over the frozen parent graph and new AGRIS-linked evidence.')
    atomic_json(work / '_report.json', report)
    atomic_json(work / '_manifest.json', dict(inputs=refs, outputs=[binding(ROOT, path) for path in
                (db_path, new_rows, work / 'exclusions.jsonl', work / '_report.json')]))
    progress('audit_complete', observations=count)
    print(json.dumps(report, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--batch', action='append', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.audit, args.run_id, *args.batch)):
        parser.error('invalid audit run IDs')
    if len(set(args.batch)) != len(args.batch):
        parser.error('duplicate acquisition batch')
    work = INTERIM / args.run_id
    with lease(work / '_worker.lock'):
        if not (work / '_manifest.json').is_file():
            audit_extension(work, INTERIM / args.audit, args.batch)


if __name__ == '__main__':
    main()
