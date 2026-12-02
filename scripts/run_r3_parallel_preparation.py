"""Resume R3 with two independently checkpointed Codex packets in flight."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import time

import run_codex_data_preparation as producer

from raed_agritrust.acquisition import lease
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.codex_recovery import archive_failed_attempts, recovery_delay
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT = producer.ROOT
RUN = 'codex-preparation-20261117-01'
OUT = ROOT / 'data/processed/codex-preparation' / RUN
SUPERVISION = ROOT / 'data/interim' / (RUN + '-supervisor')
PIPELINE_STATUS = ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_status.json'
RELEASES = ROOT / 'data/processed/r3-boundary-checked-candidates'
MODEL = 'gpt-6.1-sol'
PROXY = 'http://127.0.0.1:7890'
TARGET = 20_000
LANES = 2
PACKET_SIZE = 24
SUPPORTED = 'model_supported_uncalibrated'
SCHEMA = """
CREATE TABLE IF NOT EXISTS r3_parallel_packets(
    id TEXT PRIMARY KEY, members TEXT NOT NULL, state TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, next_at REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS r3_parallel_members(id TEXT PRIMARY KEY, packet TEXT NOT NULL);
"""


def reconcile(db):
    """Recover assignments if the legacy worker previously wrote their rows."""
    with db:
        db.execute("""UPDATE r3_parallel_packets SET state='reconciled'
            WHERE state='assigned' AND id IN (
                SELECT m.packet FROM r3_parallel_members m JOIN jobs j USING(id)
                WHERE j.state<>'pending')""")
        db.execute("""DELETE FROM r3_parallel_members WHERE packet IN (
            SELECT id FROM r3_parallel_packets WHERE state='reconciled')""")


def plan(db):
    with db:
        allocated = db.execute("SELECT count(*) FROM r3_parallel_packets WHERE state='assigned'").fetchone()[0]
        for _ in range(max(0, LANES - allocated)):
            rows = db.execute("""SELECT id FROM jobs j WHERE state='pending' AND NOT EXISTS
                (SELECT 1 FROM r3_parallel_members m WHERE m.id=j.id) ORDER BY id LIMIT ?""",
                              (PACKET_SIZE,)).fetchall()
            if not rows:
                break
            ids = [row[0] for row in rows]
            packet = digest(ids)[:24]
            db.execute("INSERT INTO r3_parallel_packets(id,members,state) VALUES(?,?,'assigned')",
                       (packet, json.dumps(ids)))
            db.executemany('INSERT INTO r3_parallel_members VALUES(?,?)', ((cid, packet) for cid in ids))
    return db.execute("""SELECT id,members,attempts FROM r3_parallel_packets
        WHERE state='assigned' AND next_at<=? ORDER BY rowid""", (time.time(),)).fetchall()


def source_members(db, members):
    records = []
    for cid in json.loads(members):
        row = db.execute("SELECT payload FROM jobs WHERE id=? AND state='pending'", (cid,)).fetchone()
        if not row:
            raise ValueError('assigned member disappeared before model invocation')
        record = json.loads(row[0])
        if (record['chunk_id'] != cid or record['split'] != 'train' or record['license'] != 'CC-BY-4.0'
                or text_hash(record['text']) != record['text_sha256']
                or not record.get('external_processing_basis')):
            raise ValueError('assigned source fails split, permission, or original text check')
        records.append(record)
    return records


def model_packet(out, packet, records):
    send = [dict(id=r['chunk_id'], text=r['text'], attribution=r['source_attribution']) for r in records]
    generated = invoke_resolved(producer.invoke, ROOT, out, packet, 'generate', send, MODEL, PROXY)
    passed, rejected = producer.check_generated(records, generated)
    if not passed:
        return passed, rejected, {}
    texts = {record['chunk_id']: record['text'] for record in records}
    request = [dict(id=item['id'], source=texts[item['id']], sample=item) for item in passed]
    review = invoke_resolved(producer.invoke, ROOT, out, packet, 'review', request, MODEL, PROXY)
    reviews = {item['id']: item for item in review['items']}
    if len(reviews) != len(passed) or set(reviews) != {item['id'] for item in passed}:
        raise ValueError('review membership differs')
    return passed, rejected, reviews


def commit_packet(db, packet, response):
    passed, rejected, reviews = response
    with db:
        for item, reason in rejected:
            db.execute("UPDATE jobs SET state='quarantine',result=? WHERE id=? AND state='pending'",
                       (json.dumps(dict(sample=item, reason=reason), ensure_ascii=False), item['id']))
        for item in passed:
            cid = item['id']
            judge = dict(reviews[cid])
            accepted = all(judge[key] is True for key in ('supported', 'agricultural', 'decision_valid'))
            q = digest(''.join(item['question'].split()))
            if accepted:
                prior = db.execute('SELECT id FROM seen_questions WHERE hash=?', (q,)).fetchone()
                if prior:
                    accepted = False
                    judge['duplicate_of'] = prior[0]
                else:
                    db.execute('INSERT INTO seen_questions VALUES(?,?)', (q, cid))
            result = dict(sample=item, review=judge, packet=packet, formal_R3_qualified=False)
            db.execute("UPDATE jobs SET state=?,result=?,question_hash=? WHERE id=? AND state='pending'",
                       (SUPPORTED if accepted else 'quarantine', json.dumps(result, ensure_ascii=False), q, cid))
        if db.execute("""SELECT 1 FROM r3_parallel_members JOIN jobs USING(id)
                         WHERE packet=? AND jobs.state='pending' LIMIT 1""", (packet,)).fetchone():
            raise ValueError('packet commit left assigned members pending')
        db.execute("UPDATE r3_parallel_packets SET state='committed' WHERE id=?", (packet,))
        db.execute('DELETE FROM r3_parallel_members WHERE packet=?', (packet,))


def verified_target_release(supported):
    """Return the sealed publication that proves the research-candidate count."""
    if supported < TARGET or not PIPELINE_STATUS.is_file():
        return None
    state = json.loads(PIPELINE_STATUS.read_text())
    release = next((row for row in state['stages'] if row['id'] == 'r3_release'), None)
    details = release['details'] if release else {}
    summary = details.get('summary', {})
    ref = details.get('manifest')
    if not ref or summary.get('research_candidates', 0) < TARGET:
        return None
    path = (ROOT / ref['path']).resolve()
    if path.parent.parent != RELEASES.resolve() or path.name != 'manifest.json':
        raise ValueError('invalid R3 release manifest location')
    verify_binding(ROOT, ref)
    outputs = json.loads(path.read_text())['outputs']
    expected = {str((path.parent / name).relative_to(ROOT)) for name in
                ('report.json', 'messages.jsonl', 'quarantine.jsonl')}
    if len(outputs) != len(expected) or {output['path'] for output in outputs} != expected:
        raise ValueError('R3 release does not bind the report, candidates, and quarantine')
    for output in outputs:
        verify_binding(ROOT, output)
    report = json.loads(path.with_name('report.json').read_text())
    if report != summary or report.get('all_rows_loaded') is not True:
        raise ValueError('R3 release count lacks a verified reload')
    candidates = report['research_candidates']
    with path.with_name('messages.jsonl').open('rb') as rows:
        observed = sum(1 for _ in rows)
    if observed != candidates or report['input_rows'] != candidates + report['quarantined']:
        raise ValueError('R3 release count differs from its sealed data')
    if report['input_rows'] > supported:
        raise ValueError('R3 release contains more inputs than this queue has supported')
    return ref


def run(db):
    db.executescript(SCHEMA)
    reconcile(db)
    archive_failed_attempts(OUT / 'receipts')
    with ThreadPoolExecutor(max_workers=LANES) as pool:
        while True:
            count = db.execute('SELECT count(*) FROM jobs WHERE state=?', (SUPPORTED,)).fetchone()[0]
            release = verified_target_release(count)
            if release is not None:
                producer.checkpoint(OUT, db, 'candidate_target_reached', target=TARGET,
                                    verified_candidate_release=release)
                break
            if not db.execute("SELECT 1 FROM jobs WHERE state='pending' LIMIT 1").fetchone():
                producer.checkpoint(OUT, db, 'source_exhausted', target=TARGET)
                break
            ready = plan(db)
            if not ready:
                time.sleep(15)
                continue
            producer.checkpoint(OUT, db, 'running', target=TARGET, parallel_packets=len(ready))
            futures = {}
            for packet, members, attempts in ready:
                records = source_members(db, members)
                future = pool.submit(model_packet, OUT, packet, records)
                futures[future] = packet, attempts
            failures = {}
            for future in as_completed(futures):
                packet, attempts = futures[future]
                try:
                    response = future.result()
                except RuntimeError as error:
                    recorded = now()
                    delay = recovery_delay(str(error), recorded, datetime.fromisoformat(recorded), attempts + 1)
                    failures[packet] = str(error), delay
                    with db:
                        db.execute('UPDATE r3_parallel_packets SET attempts=?,next_at=? WHERE id=?',
                                   (attempts + 1, time.time() + delay, packet))
                else:
                    commit_packet(db, packet, response)
                    producer.checkpoint(OUT, db, 'running', target=TARGET, last_packet=packet)
            if failures:
                archive_failed_attempts(OUT / 'receipts')
                producer.checkpoint(OUT, db, 'retry_wait', target=TARGET, packets=failures)
    producer.export(OUT, db)
    atomic_json(SUPERVISION / '_parallel-verified-terminal.json', dict(
        status=binding(ROOT, OUT / 'status.json'),
        export=binding(ROOT, OUT / 'export-manifest.json')))


def main():
    with (lease(SUPERVISION / '_controller.lock'), lease(OUT / 'worker.lock'),
          closing(sqlite3.connect(OUT / 'jobs.sqlite', timeout=30)) as db):
        for ref in json.loads((OUT / 'inputs.json').read_text())['inputs']:
            verify_binding(ROOT, ref)
        atomic_json(SUPERVISION / '_parallel-verified-input.json', dict(
            run=RUN, model=MODEL, lanes=LANES, batch_size=PACKET_SIZE, target=TARGET,
            target_basis='reloaded_boundary_checked_research_candidates',
            implementation=binding(ROOT, Path(__file__)), original=binding(ROOT, OUT / 'inputs.json')))
        run(db)


if __name__ == '__main__':
    main()
