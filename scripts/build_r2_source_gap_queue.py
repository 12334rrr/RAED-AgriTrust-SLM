"""Freeze per-question source acquisition work from verified retrieval judgments."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.consultation_queries import query_signature
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

BASE = ROOT / 'data/processed'
VERSION = 'r2-question-source-gap-v1'
ROLES = {
    'registration_validity': 'current regulatory register and dated official status',
    'label_scope': 'product-specific label from the applicable jurisdiction and version',
    'extension_guidance': 'attributed agricultural extension guidance for the scenario',
    'research_evidence': 'original study reporting matching application conditions',
}


def rows(path):
    with path.open() as stream:
        yield from map(json.loads, stream)


def build(snapshot, out):
    source = BASE / 'r2-model-review-bundles' / snapshot
    manifest = source / 'manifest.json'
    inputs = [binding(ROOT, path) for path in (manifest, Path(__file__),
              ROOT / 'src/raed_agritrust/consultation_queries.py')]
    outputs = {Path(ref['path']).name: ref for ref in json.loads(manifest.read_text())['outputs']}
    for filename in ('model-qrels.jsonl', 'query-coverage.jsonl', 'report.json'):
        ref = outputs[filename]
        if ROOT / ref['path'] != source / filename:
            raise ValueError('unexpected frozen review artifact')
        verify_binding(ROOT, ref)
        inputs.append(ref)
    baseline = json.loads((source / 'report.json').read_text())
    if not baseline['model_receipts_verified'] or not baseline['all_rows_loaded']:
        raise ValueError('unverified R2 review cannot source a gap queue')
    evidence = defaultdict(list)
    for row in rows(source / 'model-qrels.jsonl'):
        evidence[row['query_id']].append(row)
    counts = defaultdict(Counter)
    queue = out / 'acquisition-queue.jsonl'
    seen = set()
    with queue.with_suffix('.part').open('w') as stream:
        for row in rows(source / 'query-coverage.jsonl'):
            query = row['query']
            qid, split = query['query_id'], query['split']
            if split not in ('dev', 'test') or qid in seen or query_signature(query) != query['query_sha256']:
                raise ValueError('unexpected frozen query identity')
            seen.add(qid)
            pairs = evidence.pop(qid, [])
            grades = Counter(pair['grade'] for pair in pairs)
            if (any(pair['split'] != split or pair['grade'] not in (0, 1, 2) for pair in pairs)
                    or any(grades[n] != row['pair_counts'].get(f'grade_{n}', 0) for n in (0, 1, 2))):
                raise ValueError('question grades do not reconcile')
            if grades[2]:
                counts[split]['direct_support_found'] += 1
                continue
            safety = query['pesticide_safety']
            state = 'missing_direct_evidence' if grades[1] else 'no_support_found_in_frozen_pool'
            roles = (('registration_validity', 'label_scope') if safety
                     else ('extension_guidance', 'research_evidence'))
            counts[split][state] += 1
            if safety:
                counts[split]['pesticide_source_needed'] += 1
            item = dict(query_id=qid, question_sha256=query['query_sha256'], split=split,
                        source_gap=state, crop=query['crop'], scenario=query['scenario'],
                        region=query.get('region'), pesticide_safety=safety,
                        source_requirements={role: ROLES[role] for role in roles},
                        supported_subproblem_chunks=sorted({p['chunk_id'] for p in pairs if p['grade'] == 1}),
                        intended_use='source_discovery_and_review_for_heldout_retrieval',
                        answerability=None, formal_qrel_created=False)
            stream.write(json.dumps(item, ensure_ascii=False) + '\n')
    if evidence or len(seen) != baseline['queries']:
        raise ValueError('frozen query coverage differs')
    queue.with_suffix('.part').replace(queue)
    report = dict(version=VERSION, at=now(), queries=len(seen),
                  source_acquisition_rows=sum(1 for _ in rows(queue)), by_split=counts,
                  hit_at_5=None, official_qrels_created=0)
    atomic_json(out / 'report.json', report)
    atomic_json(out / 'manifest.json', dict(version=VERSION, inputs=inputs, outputs=[
        binding(ROOT, path) for path in (queue, out / 'report.json')]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.snapshot):
        parser.error('invalid source snapshot')
    out = BASE / 'r2-source-gaps' / args.snapshot
    with lease(out / 'worker.lock'):
        manifest = out / 'manifest.json'
        if manifest.is_file():
            for ref in json.loads(manifest.read_text())['outputs']:
                verify_binding(ROOT, ref)
            report = json.loads((out / 'report.json').read_text())
        else:
            report = build(args.snapshot, out)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
