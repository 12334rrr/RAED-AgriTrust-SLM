"""Search newly screened held-out PMC sources and resume rank-blind review."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from xml.etree import ElementTree

import build_retrieval_outside_pool as outside
import prepare_r4_general_pool as source_scope
import publish_r2_model_review_bundle as publisher
import run_codex_retrieval_review as reviewer

ROOT = reviewer.ROOT
from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index, build_sharded_index
from raed_agritrust.consultation_queries import query_signature
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.preparation_pipeline import PipelineState
from raed_agritrust.retrieval_annotation_pool import item_signature

VERSION = 'heldout-pmc-r2-expansion-v1'
CLEAR = 'no_linked_split_conflict_detected'
BASE = ROOT / 'data/processed'


def verified_outputs(path):
    manifest = json.loads(path.read_text())
    refs = manifest['outputs']
    for ref in refs:
        verify_binding(ROOT, ref)
    return [binding(ROOT, path), *refs]


def exact_key(record):
    return text_hash(' '.join(normalize(record['text']).split()))


def load_audit(path):
    manifest = path / '_manifest.json'
    refs = verified_outputs(manifest)
    frozen = json.loads((path / '_inputs.json').read_text())
    inputs = {ref['path']: ref for ref in json.loads(manifest.read_text())['inputs']}
    sources = {row['origin']: row['file'] for row in frozen['sources']
               if re.fullmatch(r'pmc-\d{3}-quarantine', row['origin'])}
    report = json.loads((path / '_report.json').read_text())
    if (report['status'] != 'audit_complete' or report['through_pmc_wave'] != frozen['last_wave']
            or set(sources) != {f'pmc-{wave:03d}-quarantine' for wave in range(1, frozen['last_wave'] + 1)}
            or any(inputs.get(ref['path']) != ref for ref in sources.values())):
        raise ValueError('source membership differs from completed audit')
    with closing(sqlite3.connect((path / '_audit.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        observations = defaultdict(list)
        for origin, chunk, split, family, exact, verdict in db.execute(
                """SELECT origin,chunk,split,family,exact,verdict
                   FROM observations JOIN disposition USING(n)
                   WHERE origin LIKE 'pmc-%-quarantine' AND split IN ('dev','test')"""):
            observations[chunk].append((origin, split, family, exact, verdict))
    return refs + [binding(ROOT, path / '_inputs.json')], sources, observations, frozen['last_wave']


def holdout_sources(sources, audit, train, refs):
    counts = Counter()
    records = {'dev': {}, 'test': {}}
    seen = set()
    for origin, ref in sorted(sources.items()):
        verify_binding(ROOT, ref)
        refs.append(ref)
        screen = ROOT / ref['path']
        manifest = screen.parent / 'manifest.json'
        if ref not in json.loads(manifest.read_text())['outputs']:
            raise ValueError('audited quarantine file is absent from source screening')
        refs.append(binding(ROOT, manifest))
        for row in publisher.read_rows(screen):
            record = row['record']
            cid, split = record['chunk_id'], record['split']
            if split not in records or row['reasons'] != ['heldout_or_nonproduction']:
                continue
            permission = row['permission']
            if (not row['source_math_checked'] or not row['source_span_verified']
                    or permission['decision_ref'] != record['rights_decision_ref']
                    or not permission['purposes']['index']['eligible']):
                raise ValueError('source-screen gate missing')
            if record['license'] != 'CC-BY-4.0' or not record['source_id'].startswith('pmc-'):
                counts['outside_egress_license_scope'] += 1
                continue
            key = exact_key(record)
            identities = audit.get(cid, [])
            if (origin, split, record['source_family'], key, CLEAR) not in identities:
                counts['split_excluded_or_unverified'] += 1
                continue
            if any(item[-1] != CLEAR for item in identities) or set(source_scope.source_keys(record)) & train:
                counts['split_excluded_or_train_linked'] += 1
                continue
            if key in seen or cid in records[split]:
                counts['exact_duplicate'] += 1
                continue
            if text_hash(record['text']) != record['text_sha256']:
                raise ValueError('held-out source text differs')
            seen.add(key)
            records[split][cid] = record
    return records, counts


def search_split(split, records, queries, existing, out, packet, trace):
    if not records:
        return {}
    corpus = out / f'{split}-source-corpus.jsonl'
    with corpus.open('w') as stream:
        for record in records.values():
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')
    index_path = out / f'{split}-index'
    manifest = build_sharded_index(corpus, index_path, corpus_sha256=binding(ROOT, corpus)['sha256'],
                                   n_shards=4, log=lambda _: None)
    coverage = {}
    index = ShardedBM25Index(index_path)
    try:
        physical = set()
        for shard in index.shard_paths:
            with closing(sqlite3.connect(shard.as_uri() + '?mode=ro', uri=True)) as db:
                physical.update(cid for cid, stored_split in db.execute('SELECT chunk_id,split FROM docs')
                                if stored_split == split)
        if (physical != records.keys() or index.n_docs != len(records)
                or manifest['corpus_sha256'] != binding(ROOT, corpus)['sha256']):
            raise ValueError('physical held-out index differs from source corpus')
        for query in queries:
            qid = query['query_id']
            variants = outside.search_queries(query)
            ranked = defaultdict(list)
            for channel, search in variants:
                for hit in index.search(search, top_k=32):
                    if hit.chunk_id not in existing[qid]:
                        ranked[hit.chunk_id].append((channel, hit.rank))
            scores = {cid: sum(1 / (60 + rank) for _, rank in hits) for cid, hits in ranked.items()}
            chosen, families = [], set()
            for cid in sorted(scores, key=lambda cid: (-scores[cid], cid)):
                family = records[cid]['source_family']
                if family in families:
                    continue
                families.add(family)
                chosen.append(cid)
                if len(chosen) == 4:
                    break
            for cid in sorted(chosen, key=lambda cid: digest([VERSION, qid, cid])):
                pair = dict(annotation_id=digest([VERSION, query['query_sha256'], cid]), query=query,
                            query_id=qid, source_split=split, record=records[cid], review=None,
                            formal_R2_eligible=False)
                pair['item_sha256'] = item_signature(pair)
                packet.write(json.dumps(pair, ensure_ascii=False) + '\n')
                trace.write(json.dumps(dict(query_id=qid, chunk_id=cid, channels=ranked[cid])) + '\n')
            coverage[qid] = len(chosen)
    finally:
        index.close()
    return coverage


def build_pool(out, audit):
    manifest = out / 'manifest.json'
    if manifest.is_file():
        if json.loads(manifest.read_text())['audit'] != audit.name:
            raise ValueError('immutable pool used a different audit')
        verified_outputs(manifest)
        return
    # Only an interrupted work directory owned by this stage is disposable.
    staging = out.with_name(out.name + '.building')
    if staging.is_dir():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    refs = [binding(ROOT, Path(module.__file__)) for module in (sys.modules[__name__], outside, source_scope)]
    refs.append(binding(ROOT, ROOT / 'src/raed_agritrust/auto_release/index_v2.py'))
    audit_refs, sources, membership, last_wave = load_audit(audit)
    refs.extend(audit_refs)
    train, training = source_scope.training_keys()
    refs.extend([training['inputs'], training['prior_sources']])
    records, exclusions = holdout_sources(sources, membership, train, refs)
    existing = defaultdict(set)
    for _, pool, filename, _ in publisher.POOLS:
        refs.extend(verified_outputs(pool / 'manifest.json'))
        for row in publisher.read_rows(pool / filename):
            if item_signature(row) != row['item_sha256']:
                raise ValueError('earlier R2 pair differs')
            existing[row['query_id']].add(row['record']['chunk_id'])
    queries_path = BASE / 'consultation-queries/consultation-queries-20261104-01/queries.jsonl'
    refs.append(binding(ROOT, queries_path))
    queries = publisher.read_unique(queries_path, 'query_id')
    if any(query_signature(q) != q['query_sha256'] or q['split'] not in records for q in queries.values()):
        raise ValueError('query identity or split differs')
    coverage = dict.fromkeys(queries, 0)
    with (staging / 'pairs.jsonl').open('w') as packet, (staging / 'search-trace.jsonl').open('w') as trace:
        for split, rows in records.items():
            coverage.update(search_split(split, rows, (q for q in queries.values() if q['split'] == split),
                                         existing, staging, packet, trace))
    if not sum(coverage.values()):
        raise ValueError('new source pool did not yield any pairs')
    report = dict(through_wave=last_wave, candidates_by_split={k: len(v) for k, v in records.items()},
                  eligible_queries=len(queries), no_new_hits=sum(n == 0 for n in coverage.values()),
                  pairs=sum(coverage.values()), per_query=coverage, exclusions=exclusions,
                  training_membership=training, expert_qrels=0, hit_at_5=None)
    atomic_json(staging / 'report.json', report)
    outputs = [dict(binding(ROOT, path),
                    path=str((out / path.relative_to(staging)).relative_to(ROOT)))
               for path in sorted(staging.rglob('*')) if path.is_file()]
    atomic_json(staging / 'manifest.json', dict(version=VERSION, audit=audit.name, inputs=refs, outputs=outputs))
    staging.rename(out)
    print(json.dumps(report, ensure_ascii=False), flush=True)


def prepare_review(out, pool):
    refs = verified_outputs(pool / 'manifest.json')
    for module in (reviewer, reviewer.codex, sys.modules[__name__]):
        refs.append(binding(ROOT, Path(module.__file__)))
    refs.extend(binding(ROOT, ROOT / f'src/raed_agritrust/{name}.py')
                for name in ('model_qrels', 'codex_aliases'))
    prepared, excluded, originals = [], [], {}
    for pair in publisher.read_rows(pool / 'pairs.jsonl'):
        record = pair['record']
        if (item_signature(pair) != pair['item_sha256'] or record['license'] != 'CC-BY-4.0'
                or record['split'] not in ('dev', 'test') or record['split'] != pair['query']['split']
                or record['split'] != pair['source_split'] or not record['rights_decision_ref']):
            raise ValueError('blind-review source gate differs')
        raw = ROOT / record['upstream_locator']['path']
        if raw not in originals:
            ref = binding(ROOT, raw)
            license_nodes = ElementTree.parse(raw).findall('./front/article-meta/permissions/license')
            licenses = [node for node in license_nodes if any(
                value.rstrip('/') in {'https://creativecommons.org/licenses/by/4.0',
                                      'http://creativecommons.org/licenses/by/4.0'}
                for element in node.iter() for value in element.attrib.values())]
            originals[raw] = ref, ElementTree.tostring(licenses[0], encoding='unicode') if licenses else None
            refs.append(ref)
        original, license_xml = originals[raw]
        if original['sha256'] != record['source_hash'] or text_hash(record['text']) != record['text_sha256']:
            raise ValueError('blind-review original text or source hash differs')
        if license_xml is None:
            excluded.append(dict(id=pair['annotation_id'], query_id=pair['query_id'],
                                 chunk_id=record['chunk_id'], reason='primary_permission_unresolved'))
        else:
            prepared.append(dict(pair, external_processing_basis=dict(license='CC-BY-4.0',
                                 primary_permission=license_xml,
                                 scope='original narrative, held-out Codex model qrels only')))
    if not prepared:
        raise ValueError('no original sources permitted for review')
    for name, rows in (('sources.jsonl', prepared), ('excluded.jsonl', excluded)):
        with (out / name).open('w') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    for stage in ('generation', 'review'):
        atomic_json(out / f'{stage}.schema.json', reviewer.schema())
    atomic_json(out / 'inputs.json', dict(inputs=refs, outputs=[
        binding(ROOT, out / name) for name in ('sources.jsonl', 'excluded.jsonl')],
        counts=dict(prepared=len(prepared), excluded=len(excluded), total=len(prepared) + len(excluded)),
        formal_R2_eligible=False))


def publish(pool, worker, audit, out):
    def lookup(db, ids):
        rows = original_lookup(db, ids)
        for cid, family, split, exact, verdict in db.execute("""
                SELECT o.chunk,o.family,o.split,o.exact,d.verdict
                FROM observations o JOIN wanted w ON w.chunk=o.chunk JOIN disposition d USING(n)
                WHERE o.origin LIKE 'pmc-%-quarantine'
                """):
            rows[cid].append((family, split, exact, verdict))
        return rows

    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            verified_outputs(out / 'manifest.json')
            return json.loads((out / 'report.json').read_text())
        original_lookup = publisher.make_audit_lookup
        publisher.make_audit_lookup = lookup
        publisher.AUDIT = audit
        publisher.POOLS += (('pmc-holdout', pool, 'pairs.jsonl', worker),)
        publisher.VERSION = VERSION
        return publisher.build(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('run-id', 'audit-run', 'pipeline-run'):
        parser.add_argument(f'--{name}', required=True)
    parser.add_argument('--review', action='store_true')
    args = parser.parse_args()
    if not all(re.fullmatch(r'[a-z0-9-]{3,90}', value)
               for value in (args.run_id, args.audit_run, args.pipeline_run)):
        parser.error('invalid run name')
    audit = ROOT / 'data/interim' / args.audit_run
    work = ROOT / 'data/interim' / args.run_id
    pipeline = ROOT / 'data/interim' / args.pipeline_run / '_pipeline.sqlite'
    pool = BASE / 'retrieval-outside-pool' / args.run_id
    worker = BASE / 'codex-retrieval-review' / args.run_id
    if args.review:
        reviewer.prepare = lambda out: prepare_review(out, pool)
        sys.argv = [str(Path(reviewer.__file__)), '--run-id', args.run_id]
        reviewer.main()
        return
    if not pipeline.is_file():
        raise FileNotFoundError('whole preparation pipeline missing')
    out = BASE / 'r2-model-review-bundles' / args.run_id
    with lease(work / '_controller.lock'):
        state = PipelineState(pipeline)
        try:
            state.set('r2_completion', 'building_new_holdout_pool', dict(run=args.run_id, audit=args.audit_run))
            build_pool(pool, audit)
            details = dict(run=args.run_id, pool=binding(ROOT, pool / 'manifest.json'),
                           report=json.loads((pool / 'report.json').read_text()))
            command = [sys.executable, '-u', str(Path(__file__)), *sys.argv[1:], '--review']
            if not (worker / 'manifest.json').is_file():
                state.set('r2_completion', 'reviewing_new_holdout_pairs', details)
                subprocess.run(command, cwd=ROOT, check=True)
            report = publish(pool, worker, audit, out)
            state.set('r2_completion', 'partial_model_review_verified', dict(
                details, review=binding(ROOT, worker / 'manifest.json')))
            state.set('r2_release', 'partial_candidate_release_verified', dict(
                summary=report, manifest=binding(ROOT, out / 'manifest.json')))
            print(json.dumps(report, ensure_ascii=False), flush=True)
        finally:
            state.close()


if __name__ == '__main__':
    main()
