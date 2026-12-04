"""Review new held-out passages for unresolved ordinary retrieval queries."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

import run_r2_focused_pmc_review as focus

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

base = focus.base
pub = base.publisher
ROOT, BASE = base.ROOT, base.BASE
OUTSIDE = BASE / 'retrieval-outside-pool'
RELEASES = BASE / 'r2-model-review-bundles'
GAPS = BASE / 'r2-source-gaps'
INTERIM = ROOT / 'data/interim'
VERSION = 'r2-new-heldout-source-gaps-v1'


def read(path):
    return json.loads(path.read_text())


def prior_chain(parent, refs):
    prior = RELEASES / parent / 'manifest.json'
    refs.extend(base.verified_outputs(prior))
    source = OUTSIDE / parent / 'manifest.json'
    refs.extend(base.verified_outputs(source))
    if parent == focus.TAG:
        return [focus.PRIOR, focus.TAG], read(source.with_name('report.json'))['through_wave']
    manifest = read(source)
    if manifest['version'] != VERSION or binding(ROOT, source) not in read(prior)['inputs']:
        raise ValueError('previous release does not bind the expected R2 pool')
    chain = manifest['previous_pools'] + ([parent] if manifest['pairs'] else [])
    if len(set(chain)) != len(chain) or not all(re.fullmatch('[a-z0-9-]{3,90}', name) for name in chain):
        raise ValueError('invalid previously frozen R2 pool chain')
    return chain, manifest['last_wave']


def previous_pairs(chain, refs):
    pools = tuple((pool, OUTSIDE / pool, 'pairs.jsonl', BASE / 'codex-retrieval-review' / pool)
                  for pool in chain)
    pairs, texts = defaultdict(set), set()
    for _, directory, filename, _ in (*pub.POOLS, *pools):
        refs.extend(base.verified_outputs(directory / 'manifest.json'))
        for item in pub.read_rows(directory / filename):
            qid, row = item['query_id'], item['record']
            if item['item_sha256'] != focus.item_signature(item):
                raise ValueError('previous pair signature differs')
            pairs[qid].add(row['chunk_id'])
            texts.add(base.exact_key(row))
    return pairs, texts


def fill_split(out, split, rows, queries, gaps, previous, output, trace):
    corpus = out / f'{split}-source-corpus.jsonl'
    with corpus.open('w') as stream:
        for row in rows.values():
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    if not rows:
        return {}
    path = out / f'{split}-index'
    focus.build_sharded_index(corpus, path, corpus_sha256=binding(ROOT, corpus)['sha256'],
                              n_shards=4, log=lambda _: None)
    coverage = {}
    index = focus.ShardedBM25Index(path)
    try:
        physical = set()
        for shard in index.shard_paths:
            with closing(sqlite3.connect(shard.as_uri() + '?mode=ro', uri=True)) as db:
                physical.update(cid for cid, in db.execute('SELECT chunk_id FROM docs WHERE split=?', (split,)))
        if physical != rows.keys() or index.n_docs != len(rows):
            raise ValueError('physical held-out index member mismatch')
        for gap in gaps:
            qid = gap['query_id']
            query = queries[qid]
            ranked = focus.rank_candidates(index, rows, gap, query, previous[qid])
            for score, record in ranked:
                pair = dict(annotation_id=focus.digest([VERSION, query['query_sha256'], record['chunk_id']]),
                            query_id=qid, query=query, source_split=split, record=record,
                            review=None, formal_R2_eligible=False)
                pair['item_sha256'] = focus.item_signature(pair)
                output.write(json.dumps(pair, ensure_ascii=False) + '\n')
                trace.write(json.dumps(dict(query_id=qid, chunk_id=record['chunk_id'], match=score)) + '\n')
            coverage[qid] = len(ranked)
    finally:
        index.close()
    return coverage


def build(out, audit, parent):
    path = out / 'manifest.json'
    if path.is_file():
        frozen = read(path)
        if (frozen['parent'], frozen['audit']) != (parent, audit.name):
            raise ValueError('existing R2 pool has different scope')
        base.verified_outputs(path)
        return frozen
    staging = out.with_name(out.name + '.building')
    if staging.exists():
        staging.rename(INTERIM / out.name / f'_interrupted-pool-{time.time_ns()}')
    staging.mkdir(parents=True)
    refs = [binding(ROOT, Path(module.__file__)) for module in (sys.modules[__name__], focus, base, pub)]
    chain, previous_wave = prior_chain(parent, refs)
    previous, previous_texts = previous_pairs(chain, refs)
    local, sources, membership, last = base.load_audit(audit)
    refs.extend(local)
    if last <= previous_wave:
        raise ValueError('new audit must extend the previous source wave')
    new_sources = {name: ref for name, ref in sources.items() if int(name.split('-')[1]) > previous_wave}
    train, training = base.source_scope.training_keys()
    refs.extend([training['inputs'], training['prior_sources']])
    rows, exclusions = base.holdout_sources(new_sources, membership, train, refs)
    for split in rows:
        for cid, record in list(rows[split].items()):
            if base.exact_key(record) in previous_texts:
                del rows[split][cid]
                exclusions['exact_text_already_in_previous_pools'] += 1
    query_file = BASE / 'consultation-queries/consultation-queries-20261104-01/queries.jsonl'
    refs.append(binding(ROOT, query_file))
    queries = pub.read_unique(query_file, 'query_id')
    gaps_path = GAPS / parent
    refs.extend(base.verified_outputs(gaps_path / 'manifest.json'))
    gaps = []
    for gap in pub.read_rows(gaps_path / 'acquisition-queue.jsonl'):
        query = queries[gap['query_id']]
        if (focus.query_signature(query) != gap['question_sha256'] or query['split'] != gap['split']
                or query['pesticide_safety'] != gap['pesticide_safety']):
            raise ValueError('gap does not match its frozen question')
        if not gap['pesticide_safety']:
            gaps.append(gap)
    coverage = dict.fromkeys((g['query_id'] for g in gaps), 0)
    with (staging / 'pairs.jsonl').open('w') as output, (staging / 'search-trace.jsonl').open('w') as trace:
        for split, records in rows.items():
            coverage.update(fill_split(staging, split, records, queries, (g for g in gaps if g['split'] == split),
                                       previous, output, trace))
    if sum(coverage.values()) != sum(1 for _ in pub.read_rows(staging / 'pairs.jsonl')):
        raise ValueError('new pair output does not reload')
    report = dict(version=VERSION, at=now(), parent=parent, first_wave=previous_wave + 1, through_wave=last,
                  ordinary_gaps=len(gaps), with_new_pairs=sum(count > 0 for count in coverage.values()),
                  pairs=sum(coverage.values()), per_query=coverage, source_exclusions=exclusions,
                  indexed={split: len(records) for split, records in rows.items()},
                  formal_R2_queries=0, hit_at_5=None)
    atomic_json(staging / 'report.json', report)
    outputs = [dict(binding(ROOT, item), path=str((out / item.relative_to(staging)).relative_to(ROOT)))
               for item in sorted(staging.rglob('*')) if item.is_file()]
    frozen = dict(version=VERSION, parent=parent, audit=audit.name, previous_pools=chain, last_wave=last,
                  pairs=report['pairs'], inputs=refs, outputs=outputs)
    atomic_json(staging / 'manifest.json', frozen)
    staging.rename(out)
    print(json.dumps(report), flush=True)
    return frozen


def record_empty_pool(pool, worker):
    with lease(worker / 'worker.lock'):
        manifest = worker / 'manifest.json'
        if manifest.is_file():
            base.verified_outputs(manifest)
            return
        inputs = [binding(ROOT, pool / 'manifest.json')]
        if read(pool / 'manifest.json')['pairs']:
            raise ValueError('empty review receipt requires a verified zero-pair pool')
        files = [worker / name for name in ('sources.jsonl', 'excluded.jsonl', 'results.jsonl')]
        for path in files:
            path.write_text('')
        atomic_json(manifest, dict(inputs=inputs, outputs=[binding(ROOT, path) for path in files],
                                  status='no_pairs', model_calls=0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run-id', 'audit-run', 'previous', 'pipeline-run'):
        parser.add_argument(f'--{name}', required=True)
    parser.add_argument('--review', action='store_true')
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in
               (args.run_id, args.audit_run, args.previous, args.pipeline_run)) or args.run_id == args.previous:
        parser.error('invalid audit, release or worker identity')
    pool = OUTSIDE / args.run_id
    worker = BASE / 'codex-retrieval-review' / args.run_id
    if args.review:
        base.reviewer.prepare = lambda out: base.prepare_review(out, pool)
        sys.argv = [str(Path(base.reviewer.__file__)), '--run-id', args.run_id]
        return base.reviewer.main()
    work = INTERIM / args.run_id
    audit = INTERIM / args.audit_run
    out = RELEASES / args.run_id
    pipeline = INTERIM / args.pipeline_run / '_pipeline.sqlite'
    if not pipeline.is_file():
        raise FileNotFoundError('whole preparation pipeline missing')
    with lease(work / '_controller.lock'):
        frozen = build(pool, audit, args.previous)
        if not frozen['pairs']:
            record_empty_pool(pool, worker)
        elif not (worker / 'manifest.json').is_file():
            subprocess.run([sys.executable, '-u', str(Path(__file__)), *sys.argv[1:], '--review'],
                           cwd=ROOT, check=True)
        pub.POOLS += tuple((name, OUTSIDE / name, 'pairs.jsonl', BASE / 'codex-retrieval-review' / name)
                           for name in frozen['previous_pools'])
        report = base.publish(pool, worker, audit, out)
        state = focus.PipelineState(pipeline)
        try:
            stages = {stage['id']: stage for stage in state.snapshot()['stages']}
            active = Path(stages['r2_release']['details']['manifest']['path']).parent.name
            if active not in (args.previous, args.run_id):
                raise ValueError('cannot advance an unrelated R2 release')
            details = stages['r2_completion']['details']
            state.set('r2_completion', 'partial_model_review_verified', dict(details,
                      latest_source_gap_pool=binding(ROOT, pool / 'manifest.json'),
                      through_wave=frozen['last_wave']))
            state.set('r2_release', 'partial_candidate_release_verified',
                      dict(summary=report, manifest=binding(ROOT, out / 'manifest.json')))
        finally:
            state.close()
        atomic_json(work / '_registered.json', dict(inputs=[binding(ROOT, out / 'manifest.json')],
                    through_wave=frozen['last_wave']))
        print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
