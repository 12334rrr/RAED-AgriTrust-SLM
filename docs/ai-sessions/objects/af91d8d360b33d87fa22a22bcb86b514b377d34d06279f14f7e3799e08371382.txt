"""Queue reviewed AGRIS-linked articles after exact source, licence and split replay."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import time

import audit_preparation_leakage as graph
import run_r1_pmc_source_review as worker

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT = worker.ROOT
INTERIM = worker.INTERIM
OUTPUT = worker.BASE / 'codex-knowledge-review'
MODEL = 'gpt-6.1-sol'
CLEAR = 'no_linked_split_conflict_detected'


def reviewed_scope(audit, batch, stream):
    """Read byte coordinates only for rows eligible in the expanded global graph."""
    origin = batch + '-candidates'
    decisions = audit.execute('''SELECT o.n, o.chunk, o.family, o.exact, d.verdict FROM observations o
                                 JOIN disposition d USING(n) WHERE o.origin=? ORDER BY o.n''', (origin,))
    counts = Counter()
    for n, cid, family, exact, verdict in decisions:
        start = stream.tell()
        line = stream.readline()
        if not line:
            raise ValueError('screen corpus ended before its audited rows')
        record = json.loads(line)['record']
        if (record['chunk_id'] != cid or record['source_family'] != family or record['split'] != 'train'
                or text_hash(' '.join(normalize(record['text']).split())) != exact):
            raise ValueError('screen position does not match its global audit')
        if verdict != CLEAR:
            counts['global_split_excluded'] += 1
        elif audit.execute('SELECT 1 FROM observations WHERE exact=? AND n<? LIMIT 1', (exact, n)).fetchone():
            counts['exact_duplicate'] += 1
        elif audit.execute('SELECT 1 FROM edges WHERE conditional_difference=1 AND (left_n=? OR right_n=?) LIMIT 1',
                           (n, n)).fetchone():
            counts['conditional_difference'] += 1
        elif audit.execute('SELECT 1 FROM edges WHERE right_n=? AND conditional_difference=0 LIMIT 1', (n,)).fetchone():
            counts['lexical_duplicate'] += 1
        else:
            counts['pending_original_admission'] += 1
            yield cid, origin, start, len(line), sha256(line).hexdigest()
    if stream.readline():
        raise ValueError('screen corpus has rows outside the frozen audit')
    yield dict(counts)


def prepare(out, db, audit_run, batch):
    audit_dir = INTERIM / audit_run
    audit_info = worker.read(audit_dir / '_inputs.json')
    if batch not in audit_info['batches']:
        raise ValueError('batch lacks a complete global split audit')
    audit_manifest = audit_dir / '_manifest.json'
    audit_db = graph.manifest_file(audit_manifest, '_audit.sqlite')
    manifest = worker.BASE / 'pmc-continuation-screen' / (batch + '-screen') / 'manifest.json'
    input_refs = worker.read(manifest)['inputs']
    path = graph.manifest_file(manifest, 'candidates.jsonl')
    expected, = (source['file'] for source in audit_info['sources'] if source['origin'] == batch + '-candidates')
    if path != expected:
        raise ValueError('screen corpus differs from global audit input')
    release_ref = next(ref for ref in input_refs if Path(ref['path']).name == 'consumption.json')
    parent_ref = next(ref for ref in input_refs if Path(ref['path']).name == 'state.sqlite')
    plan = INTERIM / batch / 'pmc-fulltext.json'
    config = INTERIM / batch / '_license.json'
    release = worker.read(ROOT / release_ref['path'])
    raw_bindings = (binding(ROOT, plan), binding(ROOT, config), parent_ref)
    for key, ref in zip(('plan_sha256', 'config_sha256', 'input_database_sha256'), raw_bindings):
        if release[key] != ref['sha256']:
            raise ValueError('article admission has a mismatched normalization or rights input')
    reserved, reservation_refs = worker.load_active(ROOT)
    refs = [binding(ROOT, p) for p in (Path(__file__), Path(worker.__file__), Path(worker.review.__file__),
            Path(worker.review.codex.__file__), manifest, audit_manifest, worker.TERM_EVIDENCE)]
    refs.extend([audit_db, release_ref, path, *raw_bindings, *reservation_refs])
    for ref in refs:
        verify_binding(ROOT, ref)
    frozen = dict(audit=audit_run, batch=batch, model=MODEL, inputs=refs)
    marker = out / 'preparation-inputs.json'
    if marker.is_file() and worker.read(marker) != frozen:
        raise ValueError('queue preparation inputs changed')
    if not marker.is_file():
        atomic_json(marker, frozen)
    terms = worker.verified_terms(ROOT, worker.TERM_EVIDENCE)
    source = (batch + '-candidates', ROOT / path['path'], ROOT / parent_ref['path'], plan, config)
    with (closing(sqlite3.connect(':memory:')) as selection,
          closing(worker.open_readonly(ROOT / audit_db['path'])) as audit,
          (ROOT / path['path']).open('rb') as screen):
        selection.execute('''CREATE TABLE items(chunk TEXT,origin TEXT,offset INTEGER,size INTEGER,line_sha TEXT,
                                             disposition TEXT,route TEXT)''')
        for row in reviewed_scope(audit, batch, screen):
            if isinstance(row, dict):
                counts = row
            else:
                selection.execute('INSERT INTO items VALUES(?,?,?,?,?,?,?)',
                                  (*row, 'semantic_review_pending', 'primary_article_permission_replay'))
        worker.admit_wave(db, selection, source, reserved, terms)
    admitted = dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
    if sum(admitted.values()) != counts.get('pending_original_admission', 0):
        raise ValueError('partially constructed source-review queue')
    atomic_json(out / 'generation.schema.json', worker.review.generation_schema())
    atomic_json(out / 'review.schema.json', worker.review.codex.schema(True))
    refs = [*refs, *(binding(ROOT, out / n) for n in ('generation.schema.json', 'review.schema.json'))]
    atomic_json(out / 'inputs.json', dict(frozen, inputs=refs, member_sha256=worker.membership(db),
                screen_counts=counts, admission_counts=admitted, formal_R1_qualified=0))


def review_queue(out, db, frozen):
    if frozen['member_sha256'] != worker.membership(db):
        raise ValueError('frozen source-review queue has changed')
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
            atomic_json(out / 'manifest.json', dict(inputs=[binding(ROOT, out / 'inputs.json')],
                        outputs=[binding(ROOT, out / name) for name in ('status.json', 'jobs.sqlite')]))
            return
        try:
            worker.send_batch(out, db, MODEL, batch)
            attempts = 0
        except RuntimeError as error:
            attempts += 1
            worker.archive_failed_attempts(out / 'receipts')
            delay = worker.recovery_delay(str(error), status['at'], datetime.now(timezone.utc), attempts)
            atomic_json(out / 'status.json', dict(status, status='retry_wait', reason=str(error), delay=delay))
            time.sleep(delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', required=True)
    parser.add_argument('--batch', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.audit, args.batch)):
        parser.error('invalid audit or acquisition batch name')
    out = OUTPUT / (args.batch + '-review')
    with lease(out / 'worker.lock'), closing(sqlite3.connect(out / 'jobs.sqlite')) as db:
        if (out / 'manifest.json').is_file():
            return
        (out / 'receipts').mkdir(exist_ok=True)
        db.executescript(worker.SCHEMA)
        inputs = out / 'inputs.json'
        if not inputs.is_file():
            prepare(out, db, args.audit, args.batch)
        frozen = worker.read(inputs)
        if (frozen['audit'], frozen['batch'], frozen['model']) != (args.audit, args.batch, MODEL):
            raise ValueError('review must resume with its frozen audit and model')
        review_queue(out, db, frozen)


if __name__ == '__main__':
    main()
