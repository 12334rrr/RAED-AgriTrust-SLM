"""Reconcile the frozen engineering corpus, new PMC waves and held-out evidence."""
import argparse
from collections import Counter
from functools import lru_cache
from itertools import groupby
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.near_duplicate_audit import (
    Groups, band_pairs, band_value, protected_profile, shingles, signature, tokens,
)

VERSION = 'preparation-cross-product-leakage-v1'
DOI = re.compile(r'10\.\d{4,9}/\S+', re.I)
SPLIT = {'train': 1, 'dev': 2, 'test': 4}
SCHEMA = """
CREATE TABLE IF NOT EXISTS observations(
  n INTEGER PRIMARY KEY, origin TEXT, item TEXT, chunk TEXT, family TEXT,
  split_group TEXT, split TEXT, exact TEXT, doi TEXT, signature BLOB,
  token_data BLOB, protected TEXT, reserved INTEGER);
CREATE TABLE IF NOT EXISTS bands(band INTEGER, key INTEGER, n INTEGER);
CREATE TABLE IF NOT EXISTS checkpoints(origin TEXT PRIMARY KEY, offset INTEGER, rows INTEGER);
CREATE TABLE IF NOT EXISTS band_progress(band INTEGER PRIMARY KEY, last_key INTEGER, checked INTEGER);
CREATE TABLE IF NOT EXISTS edges(left_n INTEGER, right_n INTEGER, distance INTEGER,
  overlap INTEGER, total INTEGER, conditional_difference INTEGER, PRIMARY KEY(left_n,right_n));
CREATE TABLE IF NOT EXISTS disposition(n INTEGER PRIMARY KEY, cluster INTEGER, verdict TEXT);
"""


def manifest_file(manifest, name):
    with manifest.open() as stream:
        value = json.load(stream)
    refs = value['outputs']
    if isinstance(refs, dict):
        refs = refs.values()
    ref = next(ref for ref in refs if Path(ref['path']).name == name)
    verify_binding(ROOT, ref)
    return ref


def freeze_inputs(path, last_wave, pesticide_snapshot):
    if path.exists():
        value = json.loads(path.read_text())
        if (value['last_wave'], value['pesticide_snapshot']) != (last_wave, pesticide_snapshot):
            raise ValueError('frozen audit parameters differ')
        return value
    pointer = ROOT / 'data/manifests/active-expert-review-package.json'
    base = json.loads(pointer.read_text())['manifest']
    verify_binding(ROOT, base)
    sources = []
    refs = [binding(ROOT, pointer), base, binding(ROOT, Path(__file__)),
            binding(ROOT, ROOT / 'src/raed_agritrust/near_duplicate_audit.py')]
    reserved, reservation_refs = load_active(ROOT)
    refs.extend(reservation_refs)

    def add(origin, manifest, name, shape):
        manifest = ROOT / manifest
        sources.append(dict(origin=origin, shape=shape, file=manifest_file(manifest, name)))
        refs.append(binding(ROOT, manifest))

    add('baseline', base['path'], 'review-items.jsonl', 'record')
    for wave in range(1, last_wave + 1):
        prefix = f'data/processed/pmc-continuation-screen/pmc-data-screen-20261117-01-w{wave:03d}'
        for bucket in ('candidates', 'quarantine'):
            add(f'pmc-{wave:03d}-{bucket}', f'{prefix}/manifest.json', bucket + '.jsonl', 'nested')
    add('r2', 'data/processed/retrieval-review/retrieval-review-20261104-01/manifest.json',
        'evidence-review.jsonl', 'nested')
    # R4 span evidence is tied to the original test chunk; questions and answers
    # are never passed through the source evidence fingerprint routine.
    r4 = ROOT / 'data/eval/r4-test-source-candidates-20261104-03/manifest.json'
    r4_manifest = json.loads(r4.read_text())
    for key in ('items_file', 'source_bindings'):
        verify_binding(ROOT, r4_manifest[key])
    sources.append(dict(origin='r4-span', shape='span', file=r4_manifest['items_file'],
                        sidecar=r4_manifest['source_bindings']))
    refs.append(binding(ROOT, r4))
    add('r4-pesticide', f'data/eval/codex-pesticide-snapshots/{pesticide_snapshot}/manifest.json',
        'items.jsonl', 'pesticide')
    value = dict(version=VERSION, sources=sources, inputs=refs, reserved=sorted(reserved),
                 last_wave=last_wave, pesticide_snapshot=pesticide_snapshot)
    atomic_json(path, value)
    return value


def evidence_fields(item, shape, span_bindings):
    if shape == 'span':
        source = span_bindings[item['item_id']]
        if source['source_family'] != item['source_family'] or source['split'] != item['split']:
            raise ValueError('R4 evidence split mismatch')
        return dict(source, text=item['context'], item_id=item['item_id'])
    if shape == 'pesticide':
        if item['source']['text'] != item['context'] or item['split'] != 'test':
            raise ValueError('HSE evidence context mismatch')
        return dict(text=item['context'], source_family=item['source_family'], split=item['split'],
                    item_id=item['item_id'])
    if shape == 'nested':
        return dict(item['record'], item_id=item.get('annotation_id'))
    return item


def ingest(db, source, reserved, progress):
    origin = source['origin']
    checkpoint = db.execute('SELECT offset, rows FROM checkpoints WHERE origin=?', (origin,)).fetchone()
    offset, rows = checkpoint or (0, 0)
    sidecar = source.get('sidecar')
    span_bindings = {}
    if sidecar:
        with (ROOT / sidecar['path']).open() as values:
            span_bindings = {row['item_id']: row['source'] for row in map(json.loads, values)}
    file = source['file']
    with (ROOT / file['path']).open('rb') as stream:
        stream.seek(offset)
        while line := stream.readline():
            row = evidence_fields(json.loads(line), source['shape'], span_bindings)
            text = row['text']
            family, split = row['source_family'], row['split']
            if not text.strip() or not family or split not in SPLIT:
                raise ValueError(f'invalid evidence identity in {origin} at byte {offset}')
            if row.get('text_sha256') and text_hash(text) != row['text_sha256']:
                raise ValueError('frozen evidence text hash mismatch')
            chunk = row.get('chunk_id')
            group = row.get('split_group_id')
            exact = text_hash(' '.join(normalize(text).split()))
            attribution = row.get('source_attribution') or {}
            # Earlier frozen releases store attribution as display text.
            identifiers = []
            if isinstance(attribution, dict):
                details = attribution.get('identifiers') or []
                if isinstance(details, str):
                    details = [details]
                identifiers = [attribution.get('doi'), *details]
            locator = row.get('upstream_locator') or {}
            if isinstance(locator, dict):
                identifiers.append(locator.get('upstream_id'))
            doi = next((match[0].casefold() for candidate in identifiers if isinstance(candidate, str)
                        if (match := DOI.fullmatch(candidate.removeprefix('https://doi.org/')))), None)
            # An exact text uses one lexical representative. Closure below still
            # links all exact occurrences, including references across products.
            matched = db.execute('SELECT 1 FROM observations WHERE exact=? LIMIT 1', (exact,)).fetchone()
            values = tokens(text) if not matched else []
            features = shingles(values, 3)
            fingerprint = signature(features) if len(features) >= 20 else None
            payload = (origin, row.get('item_id') or chunk, chunk, family, group,
                       split, exact, doi, fingerprint.to_bytes(8, 'big') if fingerprint is not None else None,
                       zlib.compress(json.dumps(values, ensure_ascii=False).encode()) if fingerprint is not None else None,
                       digest(protected_profile(text)) if fingerprint is not None else None, int(family in reserved))
            cursor = db.execute('INSERT INTO observations(origin,item,chunk,family,split_group,split,exact,doi,signature,token_data,protected,reserved) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)', payload)
            if fingerprint is not None:
                db.executemany('INSERT INTO bands VALUES(?,?,?)',
                               [(band, band_value(fingerprint, band), cursor.lastrowid) for band in range(4)])
            rows += 1
            offset = stream.tell()
            if rows % 10000 == 0:
                save_ingest(db, origin, offset, rows)
                progress('fingerprinting', origin=origin, observations=rows)
        if offset != file['bytes']:
            raise ValueError('source byte coverage differs')
    save_ingest(db, origin, offset, rows)


def save_ingest(db, origin, offset, rows):
    db.execute('INSERT OR REPLACE INTO checkpoints VALUES(?,?,?)', (origin, offset, rows))
    db.commit()


def compare_bands(db, progress):
    db.execute('CREATE INDEX IF NOT EXISTS band_lookup ON bands(band,key,n)')
    db.commit()

    @lru_cache(maxsize=4096)
    def features_for(n):
        packed, protected = db.execute('SELECT token_data,protected FROM observations WHERE n=?', (n,)).fetchone()
        return shingles(json.loads(zlib.decompress(packed)), 3), protected

    for band in range(4):
        last_key, checked = db.execute('SELECT last_key,checked FROM band_progress WHERE band=?',
                                       (band,)).fetchone() or (-1, 0)
        cursor = db.execute('SELECT b.key,o.n,o.signature FROM bands b JOIN observations o ON o.n=b.n WHERE b.band=? AND b.key>? ORDER BY b.key,b.n',
                            (band, last_key))
        for key, rows in groupby(cursor, key=lambda row: row[0]):
            bucket = [(n, int.from_bytes(value, 'big')) for _, n, value in rows]
            for left, right, distance in band_pairs(bucket, band):
                checked += 1
                a, a_protected = features_for(left)
                b, b_protected = features_for(right)
                overlap = len(a & b)
                total = len(a) + len(b) - overlap
                if overlap * 100 >= total * 90:
                    db.execute('INSERT INTO edges VALUES(?,?,?,?,?,?)',
                               (left, right, distance, overlap, total, int(a_protected != b_protected)))
            last_key = key
            if key % 512 == 0:
                save_band(db, band, last_key, checked)
                progress('comparing_lexical_neighbors', band=band, key=key, radius_candidates=checked)
        save_band(db, band, last_key, checked)


def save_band(db, band, key, checked):
    db.execute('INSERT OR REPLACE INTO band_progress VALUES(?,?,?)', (band, key, checked))
    db.commit()


def disposition(db):
    total, maximum = db.execute('SELECT count(*), max(n) FROM observations').fetchone()
    groups = Groups(maximum + 1)
    # Each strong relation participates in the same closure.
    for field in ('chunk', 'family', 'split_group', 'exact', 'doi'):
        for _, rows in groupby(db.execute(f'SELECT {field},n FROM observations WHERE {field} IS NOT NULL ORDER BY {field},n'),
                               key=lambda row: row[0]):
            _, first = next(rows)
            for _, n in rows:
                groups.union(first, n)
    for left, right in db.execute('SELECT left_n,right_n FROM edges'):
        groups.union(left, right)
    masks = bytearray(maximum + 1)
    for n, split, reserved in db.execute('SELECT n,split,reserved FROM observations'):
        masks[groups.find(n)] |= SPLIT[split] | (8 if reserved else 0)
    db.execute('DELETE FROM disposition')
    outcomes = Counter()

    def entries():
        for n, split in db.execute('SELECT n,split FROM observations'):
            group = groups.find(n)
            mask = masks[group]
            if (mask & 7).bit_count() > 1:
                verdict = 'quarantine_cross_split_component'
            elif split == 'train' and mask & 8:
                verdict = 'quarantine_reserved_family_component'
            else:
                verdict = 'no_linked_split_conflict_detected'
            outcomes[verdict] += 1
            yield n, group, verdict

    db.executemany('INSERT INTO disposition VALUES(?,?,?)', entries())
    db.commit()
    if sum(outcomes.values()) != total:
        raise ValueError('disposition count differs')
    return dict(outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--last-wave', type=int, required=True)
    parser.add_argument('--pesticide-snapshot', required=True)
    args = parser.parse_args()
    if (not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.run_id, args.pesticide_snapshot))
            or not 1 <= args.last_wave <= 145):
        parser.error('invalid frozen run parameters')
    work = ROOT / 'data/interim' / args.run_id

    def progress(status, **details):
        if shutil.disk_usage(ROOT).free < 20 * 2**30:
            raise OSError('minimum disk reserve reached')
        atomic_json(work / '_status.json', dict(version=VERSION, status=status, at=now(), **details))

    with lease(work / '_worker.lock'):
        if (work / '_manifest.json').exists():
            print((work / '_manifest.json').read_text())
            return
        inputs = freeze_inputs(work / '_inputs.json', args.last_wave, args.pesticide_snapshot)
        refs = inputs['inputs'] + [item['file'] for item in inputs['sources']]
        refs += [item['sidecar'] for item in inputs['sources'] if 'sidecar' in item]
        for ref in refs:
            verify_binding(ROOT, ref)
        with sqlite3.connect(work / '_audit.sqlite') as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)
            db.execute('CREATE INDEX IF NOT EXISTS exact_lookup ON observations(exact)')
            for source in inputs['sources']:
                ingest(db, source, set(inputs['reserved']), progress)
            compare_bands(db, progress)
            progress('closing_source_and_split_components')
            outcomes = disposition(db)
            report = dict(
                version=VERSION, status='audit_complete', through_pmc_wave=args.last_wave,
                observations_by_origin=dict(db.execute('SELECT origin,rows FROM checkpoints')),
                dispositions=outcomes,
                lexical_edges=db.execute('SELECT count(*) FROM edges').fetchone()[0],
                exact_texts=db.execute('SELECT count(DISTINCT exact) FROM observations').fetchone()[0],
                scope='Frozen source evidence. Radius 3 SimHash plus token-trigram Jaccard ≥0.90. '
                      'Cross-language semantic and question paraphrase recall remain unmeasured. '
                      'Results are exclusions for downstream selection, not a grant of rights or knowledge quality.',
                r1_formal_qualification_granted=False,
            )
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        db.close()
        for ref in refs:
            verify_binding(ROOT, ref)
        atomic_json(work / '_report.json', report)
        atomic_json(work / '_manifest.json', dict(inputs=refs, outputs=[
            binding(ROOT, work / '_audit.sqlite'), binding(ROOT, work / '_report.json')]))
        progress('audit_complete', dispositions=outcomes)
        print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
