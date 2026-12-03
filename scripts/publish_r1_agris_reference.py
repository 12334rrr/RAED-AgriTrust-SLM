"""Recheck reviewed AGRIS-linked evidence against the current dataset and split graph."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import time

import audit_preparation_leakage as graph
import publish_r1_pmc_combined as previous
import publish_r1_reviewed_reference as verifier
import run_r1_agris_pmc_review as agris

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import build_sharded_index
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT, OUTPUT = previous.ROOT, previous.OUTPUT


def reviewed_rows(queue, refs):
    old = previous.QUEUE
    previous.QUEUE = queue
    try:
        with closing(agris.worker.open_readonly(queue / 'jobs.sqlite')) as db:
            db.execute('BEGIN')
            yield from previous.reviewed_rows(db, refs)
    finally:
        previous.QUEUE = old


def build(out, base, audit, batches):
    refs = [binding(ROOT, Path(__file__)), binding(ROOT, Path(previous.__file__)),
            binding(ROOT, Path(verifier.__file__))]
    previous.outputs(base / 'manifest.json', refs)
    base_report = agris.worker.read(base / 'report.json')
    audit_manifest = audit / '_manifest.json'
    database = graph.manifest_file(audit_manifest, '_audit.sqlite')
    scope_path = audit / '_inputs.json'
    refs.extend([binding(ROOT, audit_manifest), database, binding(ROOT, scope_path)])
    audit_scope = agris.worker.read(scope_path)
    if set(batches) - set(audit_scope['batches']):
        raise ValueError('review queue is outside the published split audit')
    rows, exact_seen, exclusions = {}, set(), Counter()
    reviewed = Counter()
    corpus = out / 'references.jsonl'
    with (closing(agris.worker.open_readonly(ROOT / database['path'])) as db,
          corpus.open('w', encoding='utf-8') as stream,
          (out / 'excluded.jsonl').open('w', encoding='utf-8') as excluded):
        db.execute('CREATE TEMP TABLE blocked(id TEXT PRIMARY KEY)')
        db.execute('''INSERT OR IGNORE INTO blocked SELECT o.chunk FROM observations o JOIN disposition d USING(n)
                      WHERE o.chunk IS NOT NULL AND d.verdict<>?''', (agris.CLEAR,))

        def keep(record, origin=None):
            cid = record['chunk_id']
            exact = text_hash(' '.join(normalize(record['text']).split()))
            if (text_hash(record['text']) != record['text_sha256'] or record['split'] != 'train'
                    or record['formal_R1_qualified'] is not False
                    or record['intended_use'] != 'local_research_reference'):
                raise ValueError('invalid scoped R1 reference row')
            if origin:
                found = db.execute('''SELECT o.n,o.family,o.exact,o.split,d.verdict FROM observations o
                                      JOIN disposition d USING(n) WHERE o.exact=? AND o.origin=? AND o.chunk=?''',
                                   (exact, origin, cid)).fetchall()
                if len(found) != 1 or found[0][1:4] != (record['source_family'], exact, 'train'):
                    raise ValueError('review does not belong to the current split audit')
                reviewed['input'] += 1
            reason = None
            if db.execute('SELECT 1 FROM blocked WHERE id=?', (cid,)).fetchone():
                reason = 'global_split_excluded'
            elif origin and (found[0][-1] != agris.CLEAR or db.execute(
                    'SELECT 1 FROM edges WHERE conditional_difference=1 AND (left_n=? OR right_n=?) LIMIT 1',
                    (found[0][0], found[0][0])).fetchone()):
                reason = 'global_condition_or_split_excluded'
            elif cid in rows or exact in exact_seen or (origin and db.execute(
                    'SELECT 1 FROM observations WHERE exact=? AND n<? LIMIT 1', (exact, found[0][0])).fetchone()):
                reason = 'duplicate_reference'
            elif origin and db.execute('SELECT 1 FROM edges WHERE right_n=? AND conditional_difference=0 LIMIT 1',
                                       (found[0][0],)).fetchone():
                reason = 'lexical_duplicate'
            if reason:
                exclusions[reason] += 1
                excluded.write(json.dumps(dict(chunk_id=cid, origin=origin, reason=reason)) + '\n')
                return
            rows[cid] = record
            exact_seen.add(exact)
            reviewed['kept'] += int(origin is not None)
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')

        with (base / 'references.jsonl').open(encoding='utf-8') as source:
            base_count = 0
            for line in source:
                keep(json.loads(line))
                base_count += 1
        for batch in batches:
            queue = agris.OUTPUT / (batch + '-review')
            if agris.worker.read(queue / 'inputs.json')['batch'] != batch:
                raise ValueError('review input does not match the requested acquisition batch')
            for origin, record in reviewed_rows(queue, refs):
                keep(record, origin)
    if base_count != base_report['references'] or base_count + reviewed['input'] != len(rows) + sum(exclusions.values()):
        raise ValueError('combined reference accounting differs')
    shards = max(4, min(48, (len(rows) + 19_999) // 20_000))
    build_sharded_index(corpus, out / 'index', corpus_sha256=binding(ROOT, corpus)['sha256'], n_shards=shards)
    probes = verifier.verify_index(out, rows)
    report = dict(at=now(), base_snapshot=base.name, audit=audit.name, batches=batches, references=len(rows),
                  agris_reviewed=reviewed['input'], agris_retained=reviewed['kept'], excluded=dict(exclusions),
                  physical_index_membership_verified=True, all_rows_loaded=True, lookup_probe_hit_counts=probes,
                  formal_R1_qualified=0, scope='Original source evidence verified for local research reference only')
    atomic_json(out / 'report.json', report)
    products = (corpus, out / 'excluded.jsonl', out / 'report.json', *sorted((out / 'index').iterdir()))
    atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                outputs=[binding(ROOT, path) for path in products]))
    print(json.dumps(report, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('snapshot', 'base', 'audit'):
        parser.add_argument('--' + field, required=True)
    parser.add_argument('--batch', action='append', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.snapshot, args.base, args.audit, *args.batch)):
        parser.error('invalid publication input')
    if len(set(args.batch)) != len(args.batch):
        parser.error('duplicate review batch')
    out = OUTPUT / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            raise FileExistsError('immutable AGRIS reference exists')
        for path in (out / 'index', out / 'index.building'):
            if path.is_dir():
                work = agris.INTERIM / args.snapshot
                work.mkdir(parents=True, exist_ok=True)
                path.rename(work / f'_interrupted-{path.name}-{time.time_ns()}')
        build(out, OUTPUT / args.base, agris.INTERIM / args.audit, args.batch)


if __name__ == '__main__':
    main()
