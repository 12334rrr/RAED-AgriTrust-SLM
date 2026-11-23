"""Admit frozen PMC narrative to the R1 model queue and review it in place."""
import argparse
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import time
from xml.etree import ElementTree as ET

import run_codex_knowledge_review as review

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.licensed_articles import article_basis, narrative_codes, verified_terms
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.codex_recovery import archive_failed_attempts, recovery_delay
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline import jats_scope
from raed_agritrust.data_pipeline.contract import digest, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.knowledge_quality import safety_findings
from raed_agritrust.selection_view import unpack
from raed_agritrust.source_math import overlap_findings, parent_findings

ROOT = review.ROOT
BASE = ROOT / 'data/processed'
INTERIM = ROOT / 'data/interim'
TERM_EVIDENCE = ROOT / 'data/manifests/article-open-license-terms-20261026-01/evidence.json'
ACQUISITION = 'pmc-data-continuation-20261117-01'
VERSION = 'r1-pmc-narrative-model-review-v1'
SUPPORTED = 'model_supported_pending_global_audit'
SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
    origin TEXT PRIMARY KEY, path TEXT NOT NULL, checked_rows INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS articles(path TEXT PRIMARY KEY, proof TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY, origin TEXT NOT NULL, raw_path TEXT NOT NULL, offset INTEGER NOT NULL,
    length INTEGER NOT NULL, line_sha TEXT NOT NULL, state TEXT NOT NULL, admission_reason TEXT, result TEXT
);
CREATE INDEX IF NOT EXISTS review_state ON jobs(state,id);
"""


def read(path):
    return json.loads(path.read_text())


def open_readonly(path):
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)


def source_row(stream, cid, offset, length, checksum):
    if offset < 0 or not 0 < length <= 64 * 2**20:
        raise ValueError('invalid frozen source location')
    stream.seek(offset)
    line = stream.read(length)
    if sha256(line).hexdigest() != checksum:
        raise ValueError('original screened row changed')
    row = json.loads(line)
    record = row['record']
    if record['chunk_id'] != cid or text_hash(record['text']) != record['text_sha256']:
        raise ValueError('screened source identity changed')
    return row


def wave_bindings(inventory, first, last, refs):
    for wave in range(first, last + 1):
        origin = f'pmc-{wave:03d}-candidates'
        indexed = inventory.execute('SELECT path,sha256 FROM sources WHERE origin=?', (origin,)).fetchone()
        if not indexed:
            raise ValueError('missing frozen source wave')
        path, checksum = indexed
        screen = (ROOT / path).parent / 'manifest.json'
        frozen = read(screen)
        entry = next(ref for ref in frozen['outputs'] if ref['path'] == path)
        release_ref = next(ref for ref in frozen['inputs'] if Path(ref['path']).name == 'consumption.json')
        parent_ref = next(ref for ref in frozen['inputs'] if Path(ref['path']).name == 'state.sqlite')
        plan = INTERIM / ACQUISITION / f'_configs-{wave:03d}/pmc-fulltext.json'
        config = INTERIM / 'pmc-data-license-20261117-01' / f'_license-{wave:03d}.json'
        local_refs = [entry, release_ref, parent_ref, binding(ROOT, plan), binding(ROOT, config)]
        for ref in local_refs:
            verify_binding(ROOT, ref)
        release = read(ROOT / release_ref['path'])
        if (entry['sha256'] != checksum or release['plan_sha256'] != local_refs[-2]['sha256']
                or release['config_sha256'] != local_refs[-1]['sha256']
                or release['input_database_sha256'] != parent_ref['sha256']):
            raise ValueError('screen, original version, or article admission plan differs')
        refs.extend([binding(ROOT, screen), *local_refs])
        yield origin, ROOT / path, ROOT / parent_ref['path'], plan, config


def verify_screen(row, reserved):
    record = row['record']
    permission = row['permission']
    return (record['split'] == 'train' and record['source_family'] not in reserved
            and record['license'] == 'CC-BY-4.0' and record['source_id'].startswith('pmc-')
            and record['upstream_locator']['type'] == 'jats_xml'
            and row['state'] == 'machine_screened_pending_semantics' and not row['reasons']
            and row['source_span_verified'] and row['source_math_checked']
            and permission['purposes']['index']['eligible'] is True
            and permission['decision_ref'] == record['rights_decision_ref'])


def verify_span(record, parent, proof, findings, nested, risk):
    text = parent['content']['text']
    start, end = record['char_start'], record['char_end']
    if (not 0 <= start < end <= len(text) or text[start:end] != record['text']
            or text_hash(text) != record['doc_version'] or parent['source_hash'] != proof['sha256']
            or record['source_hash'] != proof['sha256'] or parent['doc_id'] != record['doc_id']
            or parent['source_family'] != record['source_family']
            or parent['upstream_locator'] != record['upstream_locator']):
        raise ValueError('review chunk differs from exact-version normalized article')
    return (safety_findings(record['text']) or overlap_findings(record, findings)
            or narrative_codes(parent, record, risk, nested))


def admit_wave(db, inventory, source, reserved, terms):
    origin, path, parent_db, plan, config = source
    if db.execute('SELECT 1 FROM sources WHERE origin=?', (origin,)).fetchone():
        return
    objects = {obj['path']: obj for obj in read(plan)['objects']}
    risk_pattern = read(config)['additional_risk_pattern']
    rows = inventory.execute("""SELECT chunk,offset,size,line_sha FROM items WHERE origin=?
        AND disposition='semantic_review_pending' AND route='primary_article_permission_replay'
        ORDER BY offset""", (origin,))
    checked = 0
    with closing(open_readonly(parent_db)) as original, path.open('rb') as screen:
        @lru_cache(maxsize=32)
        def parent_basis(rid, raw_path):
            obj = objects.get(raw_path)
            found = original.execute('SELECT payload FROM records WHERE rid=?', (rid,)).fetchone()
            if not obj or not found:
                raise ValueError('missing checksum-bound PMC original')
            parent = unpack(found[0])
            findings, proof = parent_findings(ROOT, parent)
            # Existing release proof rechecks official OA record, article identity,
            # checksum, sole primary license, exact terms version and attribution.
            try:
                basis = article_basis(ROOT, obj, terms)
            except ValueError:
                return parent, proof, None, findings, ()
            tree = ET.parse(ROOT / raw_path).getroot()
            nested = jats_scope.excluded_blocks(tree, parent['content']['text'],
                                               parent['metadata']['source_positions'])
            return parent, proof, basis, findings, nested

        for cid, offset, length, checksum in rows:
            row = source_row(screen, cid, offset, length, checksum)
            record = row['record']
            raw_path = record['upstream_locator']['path']
            if not verify_screen(row, reserved):
                reason = 'current_split_or_screen_permission_excluded'
            else:
                parent, proof, basis, findings, nested = parent_basis(record['record_id'], raw_path)
                if not basis or basis['license_name'] != 'CC-BY-4.0':
                    reason = 'primary_permission_unresolved'
                elif (basis['attribution'] != record['source_attribution']
                      or basis['article_sha256'] != proof['sha256']):
                    raise ValueError('frozen article attribution differs')
                elif verify_span(record, parent, proof, findings, nested, risk_pattern):
                    reason = 'narrative_or_safety_scope_excluded'
                else:
                    reason = None
                    db.execute('INSERT OR IGNORE INTO articles VALUES(?,?)', (raw_path, json.dumps(proof)))
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,NULL)', (
                cid, origin, raw_path, offset, length, checksum,
                'admission_excluded' if reason else 'pending', reason))
            checked += 1
    db.execute('INSERT INTO sources VALUES(?,?,?)', (origin, str(path.relative_to(ROOT)), checked))
    db.commit()
    print(json.dumps(dict(origin=origin, checked_rows=checked)), flush=True)


def membership(db):
    checksum = sha256()
    for row in db.execute("""SELECT id,origin,raw_path,offset,length,line_sha,admission_reason
                             FROM jobs ORDER BY id"""):
        checksum.update((digest(row) + '\n').encode())
    for row in db.execute('SELECT path,proof FROM articles ORDER BY path'):
        checksum.update((digest(row) + '\n').encode())
    for row in db.execute('SELECT origin,path,checked_rows FROM sources ORDER BY origin'):
        checksum.update((digest(row) + '\n').encode())
    return checksum.hexdigest()


def prepare(out, inventory_dir, first, last, db, model):
    manifest = inventory_dir / 'manifest.json'
    refs = [binding(ROOT, p) for p in (
        manifest, TERM_EVIDENCE, Path(__file__), Path(review.__file__), Path(review.codex.__file__),
        ROOT / 'src/raed_agritrust/auto_release/licensed_articles.py',
        ROOT / 'src/raed_agritrust/data_pipeline/jats_scope.py',
        ROOT / 'src/raed_agritrust/source_math.py',
        ROOT / 'src/raed_agritrust/codex_aliases.py')]
    refs.extend(read(manifest)['outputs'])
    reserved, reservations = load_active(ROOT)
    refs.extend(reservations)
    for ref in refs:
        verify_binding(ROOT, ref)
    terms = verified_terms(ROOT, TERM_EVIDENCE)
    with closing(open_readonly(inventory_dir / 'inventory.sqlite')) as inventory:
        sources = list(wave_bindings(inventory, first, last, refs))
        frozen = dict(version=VERSION, inputs=refs, first=first, last=last, model=model,
                      inventory=inventory_dir.name)
        marker = out / 'preparation-inputs.json'
        if marker.is_file():
            if read(marker) != frozen:
                raise ValueError('resumed permission review input differs')
        else:
            atomic_json(marker, frozen)
        for source in sources:
            admit_wave(db, inventory, source, reserved, terms)
    counts = dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
    expected = db.execute('SELECT sum(checked_rows) FROM sources').fetchone()[0]
    if expected != sum(counts.values()) or not counts.get('pending'):
        raise ValueError('incomplete or empty source admission')
    for ref in refs:
        verify_binding(ROOT, ref)
    atomic_json(out / 'generation.schema.json', review.generation_schema())
    atomic_json(out / 'review.schema.json', review.codex.schema(True))
    refs.extend(binding(ROOT, out / name) for name in ('generation.schema.json', 'review.schema.json'))
    atomic_json(out / 'inputs.json', dict(
        frozen, inputs=refs, counts=counts, member_sha256=membership(db),
        admitted_articles=db.execute('SELECT count(*) FROM articles').fetchone()[0],
        scope='Exact-version CC BY 4.0 narrative only; Codex review of source statements.',
        formal_R1_qualified=0))
    print(json.dumps(counts), flush=True)


def send_batch(out, db, model, batch):
    records = {}
    verified = set()
    with ExitStack() as stack:
        streams = {}
        for cid, origin, raw, offset, length, checksum in batch:
            if raw not in verified:
                proof = db.execute('SELECT proof FROM articles WHERE path=?', (raw,)).fetchone()
                if not proof:
                    raise ValueError('source permission proof missing at request time')
                verify_binding(ROOT, json.loads(proof[0]))
                verified.add(raw)
            if origin not in streams:
                path, = db.execute('SELECT path FROM sources WHERE origin=?', (origin,)).fetchone()
                streams[origin] = stack.enter_context((ROOT / path).open('rb'))
            record = source_row(streams[origin], cid, offset, length, checksum)['record']
            if record['upstream_locator']['path'] != raw:
                raise ValueError('source permission points to a different article')
            records[cid] = record
    packet = digest(list(records))[:24]
    data = [dict(id=cid, text=r['text'], attribution=r['source_attribution']) for cid, r in records.items()]
    first = invoke_resolved(review.codex.invoke, ROOT, out, packet, 'generate', data, model, 'http://127.0.0.1:7890')
    passed, results = [], {}
    for sample in first['items']:
        cid = sample['id']
        why = review.validate(sample, records[cid]['text'])
        if why:
            results[cid] = dict(sample=sample, reason=why, state='quarantine', packet=packet)
        else:
            passed.append(dict(id=cid, source=records[cid]['text'], sample=sample))
    if passed:
        second = invoke_resolved(review.codex.invoke, ROOT, out, packet, 'review', passed, model, 'http://127.0.0.1:7890')
        replies = {item['id']: item for item in second['items']}
        for item in passed:
            cid = item['id']
            judge = replies[cid]
            ok = judge['reason'].strip() and all(judge[label] is True for label in
                                                  ('supported', 'agricultural', 'decision_valid'))
            results[cid] = dict(sample=item['sample'], review=judge, state=SUPPORTED if ok else 'quarantine',
                                packet=packet, formal_R1_qualified=False)
    db.executemany('UPDATE jobs SET state=?,result=? WHERE id=?',
                   ((result['state'], json.dumps(result, ensure_ascii=False), cid)
                    for cid, result in results.items()))
    db.commit()


def work_queue(out, inventory, first, last, model):
    with lease(out / 'worker.lock'), closing(sqlite3.connect(out / 'jobs.sqlite')) as db:
        (out / 'receipts').mkdir(exist_ok=True)
        db.executescript(SCHEMA)
        inputs = out / 'inputs.json'
        if not inputs.is_file():
            prepare(out, inventory, first, last, db, model)
        frozen = read(inputs)
        if ((frozen['inventory'], frozen['first'], frozen['last'], frozen['model'])
                != (inventory.name, first, last, model) or frozen['member_sha256'] != membership(db)):
            raise ValueError('frozen queue membership or parameters differ')
        for ref in frozen['inputs']:
            verify_binding(ROOT, ref)
        attempts = 0
        while True:
            batch = db.execute("""SELECT id,origin,raw_path,offset,length,line_sha FROM jobs
                                  WHERE state='pending' ORDER BY id LIMIT 24""").fetchall()
            counts = dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
            status = dict(at=now(), status='running' if batch else 'source_queue_processed',
                          counts=counts, formal_R1_qualified=0)
            atomic_json(out / 'status.json', status)
            if not batch:
                atomic_json(out / 'manifest.json', dict(inputs=[binding(ROOT, inputs)],
                    outputs=[binding(ROOT, out / name) for name in ('status.json', 'jobs.sqlite')]))
                return
            try:
                send_batch(out, db, model, batch)
                attempts = 0
            except RuntimeError as error:
                attempts += 1
                archive_failed_attempts(out / 'receipts')
                delay = recovery_delay(str(error), status['at'], datetime.now(timezone.utc), attempts)
                atomic_json(out / 'status.json', dict(status, status='retry_wait', reason=str(error), delay=delay))
                time.sleep(delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', required=True)
    parser.add_argument('--first', type=int, required=True)
    parser.add_argument('--last', type=int, required=True)
    parser.add_argument('--model', default='gpt-6.1-sol')
    args = parser.parse_args()
    if (not re.fullmatch('[a-z0-9-]{3,90}', args.inventory)
            or not 1 <= args.first <= args.last <= 145):
        parser.error('invalid inventory or wave interval')
    inventory = BASE / 'r1-source-inventory' / args.inventory
    tag = f'r1-pmc-review-w{args.first:03d}-w{args.last:03d}'
    work_queue(BASE / 'codex-knowledge-review' / tag, inventory, args.first, args.last, args.model)


if __name__ == '__main__':
    main()
