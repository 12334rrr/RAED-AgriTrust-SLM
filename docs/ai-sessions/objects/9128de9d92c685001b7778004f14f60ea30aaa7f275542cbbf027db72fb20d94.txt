"""Publish receipt-verified original evidence to a local research reference index."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index, build_sharded_index
from raed_agritrust.codex_aliases import verified_resolution
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.knowledge_quality import safety_findings
from raed_agritrust.preparation_pipeline import PipelineState
from run_codex_knowledge_review import validate

VERSION = 'r1-model-reviewed-research-reference-v1'
QUEUE = ROOT / 'data/processed/codex-knowledge-review/codex-knowledge-20261118-01'
INPUT = ROOT / 'data/processed/evidence-review/evidence-review-20261117-01'
PIPELINE = ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_pipeline.sqlite'
MODEL_SUPPORTED = 'model_supported_pending_global_audit'


def load_json(path):
    return json.loads(path.read_text())


def snapshot_rows():
    path = QUEUE / 'jobs.sqlite'
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        counts = dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
        candidates = [(cid, json.loads(record), json.loads(review)) for cid, record, review in db.execute(
            'SELECT id,payload,result FROM jobs WHERE state=? ORDER BY id', (MODEL_SUPPORTED,))]
    if len(candidates) != counts.get(MODEL_SUPPORTED, 0):
        raise ValueError('model queue and snapshot counts differ')
    return candidates, counts


def check_inputs(parent, original, cid):
    member = parent.execute('SELECT queue,offset,length,sha FROM members WHERE cid=?', (cid,)).fetchone()
    if not member or member[0] != 'await_semantic_review':
        raise ValueError('model candidate lacks original index-approved scope')
    _, offset, size, checksum = member
    original.seek(offset)
    raw = original.read(size)
    if sha256(raw).hexdigest() != checksum:
        raise ValueError('original R1 evidence row changed')
    content = json.loads(raw)
    if content['queue'] != 'await_semantic_review' or content['record']['chunk_id'] != cid:
        raise ValueError('original R1 evidence membership mismatch')
    return content['record']


def packet_response(packet, stage, refs, cache):
    key = packet, stage
    if key in cache:
        return cache[key]
    if not re.fullmatch('[0-9a-f]{24}', packet):
        raise ValueError('invalid model receipt packet')
    path = QUEUE / 'receipts' / f'{packet}-{stage}.resolved.json'
    saved = load_json(path)
    response = verified_resolution(ROOT, saved)
    receipt_path = ROOT / saved['receipt']['path']
    request_path = receipt_path.with_name(receipt_path.name.replace('.receipt.json', '.request.json'))
    request, receipt = map(load_json, (request_path, receipt_path))
    if request['stage'] != stage or digest(request) != receipt['request_sha256']:
        raise ValueError('R1 request differs from model receipt')
    unaliased = [dict(row, id=saved['aliases'][row['id']]) for row in request['input']]
    if digest(unaliased) != saved['input_sha256']:
        raise ValueError('request inputs differ from resolved receipt')
    sent = {row['id']: row for row in unaliased}
    answers = {row['id']: row for row in response['items']}
    refs.extend([binding(ROOT, path), binding(ROOT, request_path), saved['receipt'], saved['result']])
    cache[key] = (sent, answers)
    return sent, answers


def replay(record, review, refs, cache):
    cid, packet = record['chunk_id'], review['packet']
    first_request, first_reply = packet_response(packet, 'generate', refs, cache)
    if first_request[cid] != dict(id=cid, text=record['text'], attribution=record['source_attribution']):
        raise ValueError('first model input differs from frozen source')
    sample = json.loads(json.dumps(first_reply[cid]))
    if validate(sample, record['text']) or sample != review['sample']:
        raise ValueError('R1 review labels or citation offsets differ from model reply')
    second_request, second_reply = packet_response(packet, 'review', refs, cache)
    if second_request[cid] != dict(id=cid, source=record['text'], sample=sample):
        raise ValueError('second model input differs from first reviewed citation')
    judge = second_reply[cid]
    if (judge != review['review'] or not judge['reason'].strip()
            or not all(judge[key] is True for key in ('agricultural', 'decision_valid', 'supported'))):
        raise ValueError('R1 second-pass criteria differ from verified receipt')


def prepare_audit(db, ids):
    db.execute('CREATE TEMP TABLE wanted(id TEXT PRIMARY KEY)')
    db.executemany('INSERT INTO wanted VALUES (?)', ((cid,) for cid in ids))
    lookup = {}
    for cid, split, family, exact, verdict in db.execute('''
        SELECT o.chunk,o.split,o.family,o.exact,d.verdict FROM observations o
        JOIN wanted w ON w.id=o.chunk JOIN disposition d USING(n)
        WHERE o.origin='baseline'
    '''):
        if cid in lookup:
            raise ValueError('ambiguous original baseline evidence')
        lookup[cid] = split, family, exact, verdict
    return lookup


def verify_index(out, rows):
    path = out / 'references.jsonl'
    reopened = {}
    with path.open(encoding='utf-8') as stream:
        for row in map(json.loads, stream):
            cid = row['chunk_id']
            if cid in reopened or text_hash(row['text']) != row['text_sha256']:
                raise ValueError('reference reload identity differs')
            reopened[cid] = row
    if reopened != rows:
        raise ValueError('reference reload misses audited rows')
    index = ShardedBM25Index(out / 'index')
    try:
        actual = {}
        for db in index._connections():
            for cid, split in db.execute('SELECT chunk_id,split FROM docs'):
                if cid in actual or split != 'train':
                    raise ValueError('index duplicate or held-out document')
                actual[cid] = split
        if actual != {cid: 'train' for cid in reopened} or index.n_docs != len(reopened):
            raise ValueError('physical index membership differs')
        # Exercise the serving path with three real words drawn from the corpus.
        probes = []
        for db in index._connections():
            for (term,) in db.execute('SELECT term FROM terms WHERE length(term)>3 ORDER BY df,term LIMIT 1'):
                hits = index.search(term, top_k=5)
                if not hits or any(hit.chunk_id not in reopened for hit in hits):
                    raise ValueError('retrieval smoke test failed against physical index')
                probes.append(len(hits))
                if len(probes) == 3:
                    return probes
        if not probes:
            raise ValueError('audited reference index has no searchable terms')
        return probes
    finally:
        index.close()


def build(out, audit):
    input_manifest = INPUT / 'manifest.json'
    review_input = QUEUE / 'inputs.json'
    audit_manifest = audit / '_manifest.json'
    refs = [binding(ROOT, path) for path in (Path(__file__), input_manifest, review_input, audit_manifest)]
    indexed_inputs = {Path(ref['path']).name: ref for ref in load_json(input_manifest)['outputs']}
    refs.extend(indexed_inputs[name] for name in ('review-corpus.jsonl', 'members.sqlite'))
    refs.extend(load_json(audit_manifest)['outputs'])
    reserved, reservation_refs = load_active(ROOT)
    refs.extend(reservation_refs)
    for ref in refs:
        verify_binding(ROOT, ref)
    rows, counts = snapshot_rows()
    audit_db = audit / '_audit.sqlite'
    with closing(sqlite3.connect(audit_db.as_uri() + '?mode=ro', uri=True)) as db:
        audited = prepare_audit(db, [cid for cid, _, _ in rows])
    emitted, reasons, seen = {}, Counter(), set()
    raw_refs, cache = {}, {}
    original_db = INPUT / 'members.sqlite'
    with closing(sqlite3.connect(original_db.as_uri() + '?mode=ro', uri=True)) as parent, \
            (INPUT / 'review-corpus.jsonl').open('rb') as original, \
            (out / 'references.jsonl').open('w') as references, (out / 'excluded.jsonl').open('w') as excluded:
        for cid, record, review in rows:
            known = check_inputs(parent, original, cid)
            if known != {k: v for k, v in record.items() if k != 'external_processing_basis'}:
                raise ValueError('reviewed row differs from earlier index qualification')
            replay(record, review, refs, cache)
            exact = text_hash(' '.join(normalize(record['text']).split()))
            family = record['source_family']
            if audited[cid][:3] != ('train', family, exact) or text_hash(record['text']) != record['text_sha256']:
                raise ValueError('candidate does not match frozen split/text')
            source = record['upstream_locator']['path']
            if source not in raw_refs:
                raw_refs[source] = binding(ROOT, ROOT / source)
            if raw_refs[source]['sha256'] != record['source_hash']:
                raise ValueError('original asset differs from reviewed version')
            why = []
            if family in reserved or audited[cid][-1] != 'no_linked_split_conflict_detected':
                why.append('frozen_split_or_reservation_conflict')
            if exact in seen:
                why.append('duplicate_normalized_text')
            if safety_findings(record['text']):
                why.append('requires_separate_safety_review')
            if not record.get('rights_decision_ref') or record.get('license') != 'CC-BY-4.0':
                why.append('index_permission_missing')
            if why:
                reasons.update(why)
                excluded.write(json.dumps(dict(chunk_id=cid, reasons=why)) + '\n')
                continue
            # Keep the licensed original, its positions and scope. The model
            # summary stays an annotation and is never inserted as knowledge.
            item = dict(known, research_review=review, formal_R1_qualified=False,
                        intended_use='local_research_reference')
            emitted[cid] = item
            seen.add(exact)
            references.write(json.dumps(item, ensure_ascii=False) + '\n')
    if not emitted:
        raise ValueError('no audited reference items to index')
    path = out / 'references.jsonl'
    build_sharded_index(path, out / 'index', corpus_sha256=binding(ROOT, path)['sha256'], n_shards=4)
    probes = verify_index(out, emitted)
    excluded = sum(1 for _ in (out / 'excluded.jsonl').open())
    if len(emitted) + excluded != len(rows):
        raise ValueError('research index has unaccounted input')
    report = dict(version=VERSION, at=now(), scope='Local original research references with model annotations.',
                  model_queue_counts=counts, model_positive_input=len(rows), references=len(emitted),
                  source_families=len({row['source_family'] for row in emitted.values()}),
                  excluded=excluded, exclusion_reasons=reasons, lookup_probe_hit_counts=probes,
                  all_rows_loaded=True, physical_index_membership_verified=True,
                  formal_R1_qualified=0, semantic_recall=None,
                  audited_through_wave=load_json(audit / '_report.json')['through_pmc_wave'])
    atomic_json(out / 'report.json', report)
    refs.extend(raw_refs.values())
    refs = list({ref['path']: ref for ref in refs}.values())
    products = [path, out / 'excluded.jsonl', out / 'report.json', *sorted((out / 'index').iterdir())]
    atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=[binding(ROOT, p) for p in products]))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', required=True)
    parser.add_argument('--audit-run', required=True)
    parser.add_argument('--wait-audit', action='store_true')
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.snapshot, args.audit_run)):
        parser.error('invalid run ID')
    output = ROOT / 'data/processed/r1-reviewed-reference' / args.snapshot
    audit = ROOT / 'data/interim' / args.audit_run
    with lease(output / 'worker.lock'):
        if (output / 'manifest.json').exists():
            raise FileExistsError('immutable research reference snapshot exists')
        while args.wait_audit and not (audit / '_manifest.json').exists():
            if not any(live_lease(audit / name) is True for name in ('_worker.lock', '_release-controller.lock')):
                raise RuntimeError('frozen split audit stopped without a complete manifest')
            time.sleep(30)
        result = build(output, audit)
        if PIPELINE.is_file():
            state = PipelineState(PIPELINE)
            try:
                stage = 'r1_release'
                state.set(stage, 'partial_candidate_release_verified', dict(
                    summary=result, manifest=binding(ROOT, output / 'manifest.json')))
            finally:
                state.close()
        print(json.dumps(result, ensure_ascii=False))
