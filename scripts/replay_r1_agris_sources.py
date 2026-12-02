"""Replay frozen AGRIS records directly from ODS XML for local research use."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release import agris_metadata as scope
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline import adapters
from raed_agritrust.data_pipeline.contract import normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.field_layer import declared_script_conflict, detect_script
from raed_agritrust.knowledge_quality import safety_findings

PROCESSED = ROOT / 'data/processed'
MANIFESTS = ROOT / 'data/manifests'
INVENTORY = PROCESSED / 'r1-source-inventory'
EVIDENCE = PROCESSED / 'evidence-review/evidence-review-20261117-01/manifest.json'
RULES = ROOT / 'configs/acquisition/global-expansion-20261024/legacy-abstract-scope-v4.json'
BASE_DIR = PROCESSED / 'r1-agris-source-replay'
PACKAGES = ('global-agris-metadata-scope-20261025-01', 'global-agris-current-metadata-scope-20261026-01')
LEGACY_SCOPE = 'global-legacy-boundary-20261028-index'
VERSION = 'r1-agris-ods-original-replay-v1'
DOI = re.compile(r'(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)?(10\.\d{4,9}/[^\s<>"?#]+)\Z', re.I)
SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoints(phase TEXT PRIMARY KEY,last_offset INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS records(
    id TEXT PRIMARY KEY, offset INTEGER NOT NULL, size INTEGER NOT NULL, line_sha TEXT NOT NULL,
    package TEXT NOT NULL, package_sha TEXT NOT NULL, xml_id TEXT NOT NULL, xml_ordinal INTEGER NOT NULL,
    family TEXT NOT NULL, language TEXT NOT NULL, original_disposition TEXT NOT NULL,
    scope_state TEXT NOT NULL, reasons TEXT NOT NULL DEFAULT '[]', source_role TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS package_records ON records(package, xml_ordinal);
CREATE TABLE IF NOT EXISTS packages(path TEXT PRIMARY KEY,binding TEXT,rows INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS discovery(doi TEXT NOT NULL, family TEXT NOT NULL,
    PRIMARY KEY(doi,family)) WITHOUT ROWID;
"""


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)


def contained_ref(manifest, field, name):
    matches = [ref for ref in read(manifest)[field] if Path(ref['path']).name == name]
    if len(matches) != 1:
        raise ValueError(f'not exactly one frozen {name} reference')
    return matches[0]


def freeze(out, source):
    inv = source / 'manifest.json'
    inventory_ref = contained_ref(inv, 'outputs', 'inventory.sqlite')
    evidence_ref = contained_ref(EVIDENCE, 'outputs', 'review-corpus.jsonl')
    rights_ref = contained_ref(EVIDENCE, 'inputs', 'purpose-qualification.sqlite')
    refs = [binding(ROOT, p) for p in (Path(__file__), inv, EVIDENCE, RULES,
                                       Path(adapters.__file__), Path(scope.__file__))]
    refs.extend((inventory_ref, evidence_ref, rights_ref))
    hashes = {}
    for name in PACKAGES:
        path = MANIFESTS / name / 'evidence.json'
        config = read(path)
        refs.append(binding(ROOT, path))
        header = binding(ROOT, ROOT / config['header_audit_ref'])
        if header['sha256'] != config['header_audit_sha256']:
            raise ValueError('frozen AGRIS metadata header audit changed')
        refs.append(header)
        for package in config['source_bindings']:
            hashes[package['path']] = (package['sha256'], package['bytes'])
    legacy = MANIFESTS / LEGACY_SCOPE / 'consumption.json'
    consumed = read(legacy)['input']
    origin = ROOT / consumed['consumption_path']
    ref = binding(ROOT, origin)
    if ref['sha256'] != consumed['consumption_sha256']:
        raise ValueError('legacy AGRIS scope-of-use evidence changed')
    refs.extend((binding(ROOT, legacy), ref))
    for path, checksum in read(origin)['raw_package_hashes'].items():
        if path in hashes and hashes[path][0] != checksum:
            raise ValueError('scope releases disagree about a package version')
        hashes.setdefault(path, (checksum, None))
    for ref in (inventory_ref, evidence_ref, rights_ref):
        verify_binding(ROOT, ref)
    frozen = dict(version=VERSION, inventory=source.name, inputs=refs)
    marker = out / '_inputs.json'
    if marker.is_file() and read(marker) != frozen:
        raise ValueError('AGRIS replay inputs changed; use a new run')
    if not marker.is_file():
        atomic_json(marker, frozen)
    return frozen, hashes, tuple(ROOT / ref['path'] for ref in (inventory_ref, evidence_ref, rights_ref))


def source_row(stream, cid, offset, size, checksum):
    if offset < 0 or not 0 < size <= 64 * 2**20:
        raise ValueError('invalid AGRIS review row location')
    stream.seek(offset)
    raw = stream.read(size)
    if len(raw) != size or sha256(raw).hexdigest() != checksum:
        raise ValueError('frozen AGRIS candidate changed')
    row = json.loads(raw)
    record = row['record']
    if row['queue'] != 'await_semantic_review' or record['chunk_id'] != cid or record['split'] != 'train':
        raise ValueError('frozen AGRIS candidate identity differs')
    return record


def catalog(out, db, inventory, evidence, rights, reserved):
    previous = db.execute("SELECT last_offset FROM checkpoints WHERE phase='catalog'").fetchone()
    if previous == (-1,):
        return
    with (closing(readonly(inventory)) as frozen, closing(readonly(rights)) as permission,
          evidence.open('rb') as stream):
        ref = frozen.execute("SELECT path FROM sources WHERE origin='baseline'").fetchone()
        if not ref or ROOT / ref[0] != evidence:
            raise ValueError('AGRIS baseline is bound to another corpus')
        expected, = frozen.execute("SELECT count(*) FROM items WHERE publisher='agris'").fetchone()
        rows = frozen.execute("""SELECT chunk,offset,size,line_sha,family,language,disposition FROM items
             WHERE publisher='agris' AND origin='baseline' AND offset>? ORDER BY offset""",
                              (previous[0] if previous else -1,))
        while batch := rows.fetchmany(5000):
            with db:
                for cid, offset, size, checksum, family, language, disposition in batch:
                    record = source_row(stream, cid, offset, size, checksum)
                    location = record['upstream_locator']
                    if (location['type'] != 'agris' or location['dataset'] != 'AGRIS-ODS'
                            or location['coordinate_system'] != 'BibliographicResource_ordinal_zero_based'
                            or not location['upstream_id'] or type(location['position']) is not int
                            or location['position'] < 0 or record['source_family'] != family
                            or record['language'] != language or not record.get('rights_decision_ref')):
                        raise ValueError('invalid original AGRIS scope or locator')
                    existing = permission.execute('SELECT source_id,family,split,purposes FROM members WHERE cid=?',
                                                  (cid,)).fetchone()
                    if not existing or existing[:3] != (record['source_id'], family, 'train'):
                        raise ValueError('AGRIS row lacks matching purpose ledger evidence')
                    purposes = json.loads(existing[3])
                    reason = None
                    if purposes.get('index') != 'yes':
                        reason = 'existing_index_permission_unresolved'
                    elif family in reserved:
                        reason = 'current_reserved_evaluation_family'
                    db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
                        cid, offset, size, checksum, location['path'], record['source_hash'], location['upstream_id'],
                        location['position'], family, language, disposition, 'pending' if reason is None else 'quarantine',
                        json.dumps([reason] if reason else []), ''))
                db.execute("INSERT OR REPLACE INTO checkpoints VALUES('catalog',?)", (batch[-1][1],))
            atomic_json(out / '_status.json', dict(at=now(), status='cataloguing', inventoried_offset=batch[-1][1],
                                                   expected_records=expected))
        if db.execute('SELECT count(*) FROM records').fetchone()[0] != expected:
            raise ValueError('AGRIS source inventory coverage differs')
        with db:
            db.execute("INSERT OR REPLACE INTO checkpoints VALUES('catalog',-1)")


def evaluate_record(raw, record, packages, rules):
    source = record['upstream_locator']
    if (raw['_source_ordinal'], raw['record_id']) != (source['position'], source['upstream_id']):
        return ['xml_resource_identity_mismatch'], 'unverified'
    content, metadata, kind, _ = adapters.agris_content(raw)
    parent = dict(content=content, metadata={**metadata, 'language': record['language']},
                  record_type=kind, upstream_locator=source, source_hash=record['source_hash'])
    text = content['text']
    start, end = record['char_start'], record['char_end']
    if (text_hash(text) != record['doc_version'] or not 0 <= start < end <= len(text)
            or text[start:end] != record['text'] or text_hash(record['text']) != record['text_sha256']):
        return ['original_xml_text_or_span_mismatch'], 'unverified'
    reasons = scope.abstract_codes(parent, record, packages, rules)
    if declared_script_conflict(record['language'], detect_script(record['text'])):
        reasons.append('language_script_conflict')
    if safety_findings(record['text']):
        reasons.append('additional_safety_review_required')
    return sorted(set(reasons)), metadata['evidence_class']


def replay_package(db, stream, path, version, rules):
    selected = db.execute('''SELECT id,offset,size,line_sha,xml_id,xml_ordinal,family,original_disposition,package_sha
                            FROM records WHERE package=? AND scope_state='pending' ORDER BY xml_ordinal,offset''',
                          (path,)).fetchall()
    package = scope.local(ROOT, path)
    ref = binding(ROOT, package) if version and package.is_file() else None
    if (ref is None or ref['sha256'] != version[0] or version[1] not in (None, ref['bytes'])
            or any(row[-1] != ref['sha256'] for row in selected)):
        db.execute("""UPDATE records SET scope_state='quarantine',reasons=?
                       WHERE package=? AND scope_state='pending'""", ('["frozen_package_scope_unverified"]', path))
        return None, len(selected)
    expected = defaultdict(list)
    for row in selected:
        expected[row[5]].append(row)
    proof = {path: ref}
    for raw in adapters.iter_agris(package, {row[4] for row in selected}):
        members = expected.pop(raw['_source_ordinal'], [])
        for cid, offset, size, checksum, _, _, family, original, _ in members:
            record = source_row(stream, cid, offset, size, checksum)
            reasons, role = evaluate_record(raw, record, proof, rules)
            if original != 'semantic_review_pending':
                reasons.append('existing_inventory:' + original)
            state = 'quarantine' if reasons else 'local_index_review_ready'
            db.execute('UPDATE records SET scope_state=?,reasons=?,source_role=? WHERE id=?',
                       (state, json.dumps(reasons), role, cid))
            if state == 'local_index_review_ready':
                dois = {match[1].casefold() for value in raw['identifiers'] if (match := DOI.fullmatch(value.strip()))}
                db.executemany('INSERT OR IGNORE INTO discovery VALUES(?,?)', ((doi, family) for doi in dois))
    for members in expected.values():
        db.executemany('UPDATE records SET scope_state=?,reasons=? WHERE id=?',
                       (('quarantine', '["xml_resource_not_found_at_frozen_location"]', row[0]) for row in members))
    if (package.stat().st_size, package.stat().st_mtime_ns) != (ref['bytes'], ref['mtime_ns']):
        raise ValueError('original package changed during XML replay')
    return ref, len(selected)


def run(out, source):
    frozen, hashes, (inventory, evidence, rights) = freeze(out, source)
    reserved, reservation_refs = load_active(ROOT)
    mark = out / '_reservations.json'
    reservation_refs = sorted(reservation_refs, key=lambda ref: ref['path'])
    if mark.is_file() and read(mark) != reservation_refs:
        raise ValueError('AGRIS review split reservations changed; use a new run')
    if not mark.is_file():
        atomic_json(mark, reservation_refs)
    database = out / 'replay.sqlite'
    rules = read(RULES)['rules']
    with closing(sqlite3.connect(database, timeout=30)) as db, evidence.open('rb') as stream:
        db.executescript(SCHEMA)
        catalog(out, db, inventory, evidence, rights, reserved)
        paths = db.execute("SELECT DISTINCT package FROM records WHERE scope_state='pending' ORDER BY package").fetchall()
        for path, in paths:
            with db:
                ref, covered = replay_package(db, stream, path, hashes.get(path), rules)
                db.execute('INSERT INTO packages VALUES(?,?,?)', (path, json.dumps(ref), covered))
            atomic_json(out / '_status.json', dict(at=now(), status='replaying_xml',
                        packages_processed=db.execute('SELECT count(*) FROM packages').fetchone()[0],
                        counts=dict(db.execute('SELECT scope_state,count(*) FROM records GROUP BY scope_state'))))
        counts = dict(db.execute('SELECT scope_state,count(*) FROM records GROUP BY scope_state'))
        if counts.get('pending') or not sum(counts.values()):
            raise ValueError('AGRIS replay not fully resolved')
        reasons = Counter(reason for payload, in db.execute('SELECT reasons FROM records') for reason in json.loads(payload))
        doi_file = out / 'doi-discovery.jsonl'
        n = 0
        with doi_file.open('w', encoding='utf-8') as handle:
            for doi, families in db.execute('SELECT doi,count(*) FROM discovery GROUP BY doi ORDER BY doi'):
                handle.write(json.dumps(dict(doi=doi, agris_source_families=families, discovery_only=True)) + '\n')
                n += 1
        refs = [*frozen['inputs'], *reservation_refs]
        refs.extend(json.loads(ref) for ref, in db.execute("SELECT binding FROM packages WHERE binding<>'null'"))
        report = dict(version=VERSION, at=now(), inventory=source.name, counts=counts, quarantine_reasons=reasons,
                      languages=dict(db.execute("""SELECT language,count(*) FROM records WHERE scope_state=
                          'local_index_review_ready' GROUP BY language""")),
                      packages_replayed=db.execute("SELECT count(*) FROM packages WHERE binding<>'null'").fetchone()[0],
                      discovery_dois=n, formal_R1_qualified=0, semantic_accuracy=None,
                      purposes={'index': 'existing local research metadata scope only', 'train': 'unknown',
                                'distill': 'unknown', 'external_teacher': 'unknown', 'redistribute': 'unknown'})
        if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
            raise ValueError('AGRIS replay work database integrity check failed')
    with closing(readonly(database)) as db, doi_file.open(encoding='utf-8') as handle:
        if (dict(db.execute('SELECT scope_state,count(*) FROM records GROUP BY scope_state')) != counts
                or sum(1 for line in handle if json.loads(line)['discovery_only'] is True) != n):
            raise ValueError('AGRIS replay reload coverage differs')
    atomic_json(out / 'report.json', dict(report, all_rows_loaded=True))
    atomic_json(out / 'manifest.json', dict(inputs=refs,
                outputs=[binding(ROOT, path) for path in (database, doi_file, out / 'report.json')]))
    atomic_json(out / '_status.json', dict(at=now(), status='verified', counts=counts))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', required=True)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.inventory, args.run_id)):
        parser.error('invalid run ID')
    out = BASE_DIR / args.run_id
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('AGRIS replay publication is immutable')
        print(json.dumps(run(out, INVENTORY / args.inventory), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
