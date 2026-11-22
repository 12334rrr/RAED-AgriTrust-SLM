"""Combine both completed R2 pools into a split-checked local model review bundle."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.codex_aliases import verified_resolution
from raed_agritrust.consultation_queries import query_signature
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.model_qrels import agreed_judgment
from raed_agritrust.retrieval_annotation_pool import item_signature
from raed_agritrust.preparation_pipeline import PipelineState

BASE = ROOT / 'data/processed'
POOLS = (
    ('original', BASE / 'retrieval-review/retrieval-review-20261104-01', 'evidence-review.jsonl',
     BASE / 'codex-retrieval-review/codex-retrieval-20261117-01'),
    ('outside', BASE / 'retrieval-outside-pool/outside-pool-20261118-01', 'pairs.jsonl',
     BASE / 'codex-retrieval-review/codex-outside-pool-20261118-01'),
)
AUDIT = ROOT / 'data/interim/preparation-leakage-20261118-02'
PIPELINE = ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_pipeline.sqlite'
VERSION = 'r2-merged-model-review-bundle-v1'


def read_rows(path):
    with path.open(encoding='utf-8') as stream:
        yield from map(json.loads, stream)


def read_unique(path, key):
    rows = {}
    for row in read_rows(path):
        if row[key] in rows:
            raise ValueError('duplicate ID in ' + path.name)
        rows[row[key]] = row
    return rows


def freeze_manifest(path, refs):
    refs.append(binding(ROOT, path))
    manifest = json.loads(path.read_text())
    for ref in manifest['outputs']:
        verify_binding(ROOT, ref)
        refs.append(ref)
    return manifest


def load_packet(directory, packet, stage, receipt_cache, refs):
    key = directory, packet, stage
    if key in receipt_cache:
        return receipt_cache[key]
    if not re.fullmatch('[0-9a-f]{24}', packet):
        raise ValueError('invalid source receipt packet')
    path = directory / 'receipts' / f'{packet}-{stage}.resolved.json'
    saved = json.loads(path.read_text())
    response = verified_resolution(ROOT, saved)
    flag = ROOT / saved['receipt']['path']
    request_path = flag.with_name(flag.name.replace('.receipt.json', '.request.json'))
    request = json.loads(request_path.read_text())
    actual = json.loads(flag.read_text())
    if request['stage'] != stage or actual['request_sha256'] != digest(request):
        raise ValueError('blind review receipt request differs')
    inputs = {}
    for row in request['input']:
        if set(row) != {'id', 'query', 'text', 'attribution'}:
            raise ValueError('reviewer input contains non-blind fields')
        unique_id = saved['aliases'][row['id']]
        if unique_id in inputs:
            raise ValueError('duplicate blind review input')
        inputs[unique_id] = dict(row, id=unique_id)
    if digest(list(inputs.values())) != saved['input_sha256']:
        raise ValueError('blind review input identity differs')
    replies = {item['id']: item for item in response['items']}
    refs.extend([binding(ROOT, path), binding(ROOT, request_path), saved['receipt'], saved['result']])
    receipt_cache[key] = (inputs, replies)
    return inputs, replies


def validate_model_result(directory, pair, result, receipt_cache, refs):
    record = pair['record']
    expected = (pair['query_id'], record['chunk_id'], record['source_family'], pair['source_split'])
    if expected != (result['query_id'], result['chunk_id'], result['source_family'], result['split']):
        raise ValueError('stored model result changes pair identity')
    if result['input_sha256'] != digest(pair):
        raise ValueError('review input differs from source')
    rid = pair['annotation_id']
    expected_input = dict(id=rid, query=pair['query']['question'], text=record['text'],
                          attribution=record['source_attribution'])
    replies = []
    for field, stage in (('first', 'generate'), ('second', 'review')):
        inputs, response = load_packet(directory, result['packet'], stage, receipt_cache, refs)
        if inputs[rid] != expected_input:
            raise ValueError('blind request text differs from the frozen query/record')
        proposed = {key: value for key, value in result['review'][field].items() if key not in ('start', 'end')}
        if proposed != response[rid]:
            raise ValueError('saved judgment differs from model reply')
        replies.append(response[rid])
    try:
        judgment = agreed_judgment(record['text'], *replies)
    except ValueError:
        if result['review']['relevance'] is not None or result['review']['review_status'] != 'quarantine':
            raise
        return None, 'invalid_model_evidence'
    if judgment != result['review']:
        raise ValueError('model judgment changes after replay')
    if judgment['relevance'] is None:
        return None, 'model_disagreement'
    return judgment, None


def make_audit_lookup(db, ids):
    db.execute('CREATE TEMP TABLE wanted(chunk TEXT PRIMARY KEY)')
    db.executemany('INSERT INTO wanted VALUES(?)', ((cid,) for cid in ids))
    member_rows = defaultdict(list)
    for chunk, family, split, exact, verdict in db.execute('''
        SELECT o.chunk,o.family,o.split,o.exact,d.verdict
        FROM observations o JOIN wanted w ON w.chunk=o.chunk JOIN disposition d USING(n)
        WHERE o.origin='baseline' OR o.origin='r2'
    '''):
        member_rows[chunk].append((family, split, exact, verdict))
    return member_rows


def classify(pool, pair, prepared, excluded, results, audit, cache, refs):
    rid = pair['annotation_id']
    record = pair['record']
    family, split = record['source_family'], record['split']
    expected = (family, split, text_hash(' '.join(normalize(record['text']).split())))
    audit_rows = audit[record['chunk_id']]
    if not any(row[:3] == expected for row in audit_rows):
        raise ValueError('R2 evidence missing from frozen split audit')
    if rid in prepared:
        original = {key: value for key, value in prepared[rid].items() if key != 'external_processing_basis'}
        if original != pair:
            raise ValueError('model queue evidence differs from frozen pair')
        review, reason = validate_model_result(pool, prepared[rid], results[rid], cache, refs)
    else:
        skip = excluded[rid]
        if (skip['query_id'], skip['chunk_id']) != (pair['query_id'], record['chunk_id']):
            raise ValueError('excluded record identity differs')
        review, reason = None, 'external_processing_excluded'
    conflict = any(row[-1] != 'no_linked_split_conflict_detected' for row in audit_rows)
    disposition = ('quarantine_split_conflict' if conflict else reason or 'model_agreement')
    return review, disposition


def build(out):
    refs = [binding(ROOT, Path(__file__))]
    queries_path = BASE / 'consultation-queries/consultation-queries-20261104-01/queries.jsonl'
    refs.append(binding(ROOT, queries_path))
    queries = read_unique(queries_path, 'query_id')
    if any(q['query_sha256'] != query_signature(q) for q in queries.values()):
        raise ValueError('frozen query signatures differ')
    inventory = []
    seen_pairs = set()
    for origin, pool, filename, worker in POOLS:
        freeze_manifest(pool / 'manifest.json', refs)
        freeze_manifest(worker / 'manifest.json', refs)
        pairs = read_unique(pool / filename, 'annotation_id')
        prepared = read_unique(worker / 'sources.jsonl', 'annotation_id')
        excluded = read_unique(worker / 'excluded.jsonl', 'id')
        results = read_unique(worker / 'results.jsonl', 'annotation_id')
        if set(prepared) & set(excluded) or set(pairs) != set(prepared) | set(excluded) or set(results) != set(prepared):
            raise ValueError('incomplete original/prepared/excluded/model-result membership')
        for pair in pairs.values():
            record = pair['record']
            signature = item_signature(pair)
            qid, cid = pair['query_id'], record['chunk_id']
            if ((qid, cid) in seen_pairs or signature != pair['item_sha256']
                    or pair['query'] != queries[qid] or record['split'] != queries[qid]['split']
                    or record['split'] != pair['source_split'] or text_hash(record['text']) != record['text_sha256']):
                raise ValueError('invalid or overlapping R2 source pair')
            seen_pairs.add((qid, cid))
        inventory.append((origin, worker, pairs, prepared, excluded, results))
    freeze_manifest(AUDIT / '_manifest.json', refs)
    with closing(sqlite3.connect((AUDIT / '_audit.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        identifiers = {cid for _, cid in seen_pairs}
        audit = make_audit_lookup(db, identifiers)
    grades, states = Counter(), Counter()
    by_query = defaultdict(Counter)
    cache = {}
    evidence = {}
    with (out / 'pair-dispositions.jsonl').open('w') as index, (out / 'model-qrels.jsonl').open('w') as qrels:
        for origin, worker, pairs, prepared, excluded, results in inventory:
            for pair in pairs.values():
                model_review, state = classify(worker, pair, prepared, excluded, results, audit, cache, refs)
                query = pair['query']
                record = pair['record']
                rid, qid, cid = pair['annotation_id'], query['query_id'], record['chunk_id']
                states[state] += 1
                by_query[qid][state] += 1
                row = dict(annotation_id=rid, query_id=qid, chunk_id=cid, split=query['split'],
                           pool=origin, disposition=state, source_family=record['source_family'])
                index.write(json.dumps(row, ensure_ascii=False) + '\n')
                if state == 'model_agreement':
                    grade = model_review['relevance']
                    qrels.write(json.dumps(dict(row, grade=grade, judgments=model_review), ensure_ascii=False) + '\n')
                    grades[str(grade)] += 1
                    by_query[qid][f'grade_{grade}'] += 1
                    evidence[cid] = dict(chunk_id=cid, split=record['split'], text=record['text'],
                               text_sha256=record['text_sha256'], source_family=record['source_family'],
                               source_attribution=record['source_attribution'])
    with (out / 'evidence.jsonl').open('w') as stream:
        for row in evidence.values():
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    with (out / 'query-coverage.jsonl').open('w') as stream:
        for qid, query in queries.items():
            stream.write(json.dumps(dict(query=query, pair_counts=by_query[qid],
                                         answerability=None, independently_adjudicated=False), ensure_ascii=False) + '\n')
    reloaded = list(read_rows(out / 'model-qrels.jsonl'))
    if len(reloaded) != sum(grades.values()) or sum(1 for _ in read_rows(out / 'pair-dispositions.jsonl')) != len(seen_pairs):
        raise ValueError('R2 bundle row coverage differs')
    for row in reloaded:
        text = evidence[row['chunk_id']]['text']
        for name in ('first', 'second'):
            judgment = row['judgments'][name]
            if judgment['relevance'] and text[judgment['start']:judgment['end']] != judgment['quote']:
                raise ValueError('source quote fails reload')
    report = dict(version=VERSION, at=now(), queries=len(queries), all_pairs=len(seen_pairs),
                  dispositions=states, model_qrel_grades=grades, model_qrels=len(reloaded),
                  queries_with_direct_support=sum(counts['grade_2'] > 0 for counts in by_query.values()),
                  queries_with_partial_or_direct_support=sum(counts['grade_1'] + counts['grade_2'] > 0
                                                            for counts in by_query.values()),
                  original_evidence_records=len(evidence), model_receipts_verified=True, all_rows_loaded=True,
                  formal_R2_queries=0, hit_at_5=None,
                  scope='Local model review and source evidence. Grade 0 excludes unavailable, disputed and '
                        'split-conflicting pairs. Independent labels and query answerability remain pending.')
    atomic_json(out / 'report.json', report)
    names = ('pair-dispositions.jsonl', 'model-qrels.jsonl', 'evidence.jsonl', 'query-coverage.jsonl', 'report.json')
    atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                                           outputs=[binding(ROOT, out / name) for name in names]))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.snapshot):
        parser.error('invalid run ID')
    out = BASE / 'r2-model-review-bundles' / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('immutable R2 bundle exists')
        report = build(out)
        if PIPELINE.is_file():
            state = PipelineState(PIPELINE)
            try:
                state.set('r2_release', 'partial_candidate_release_verified',
                          dict(summary=report, manifest=binding(ROOT, out / 'manifest.json')))
            finally:
                state.close()
        print(json.dumps(report, ensure_ascii=False))
