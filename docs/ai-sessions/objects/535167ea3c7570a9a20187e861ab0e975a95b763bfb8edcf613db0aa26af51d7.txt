"""Freeze and verify the four locally consumable data-preparation products."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, question_key, row_hash, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

VERSION = 'raed-unified-research-data-candidates-v1'
OUTPUT = ROOT / 'data/processed/unified-data-preparation'
PIPELINE = ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_pipeline.sqlite'
COMPONENTS = {
    'r1': ('data/processed/r1-reviewed-reference', 'references.jsonl', 'local_reference_search'),
    'r2': ('data/processed/r2-model-review-bundles', 'model-qrels.jsonl', 'local_evidence_and_model_qrels'),
    'r3': ('data/processed/r3-boundary-checked-candidates', 'messages.jsonl', 'research_qa_review'),
    'r4': ('data/eval/r4-model-candidate-bundles', 'items.jsonl', 'held_out_candidate_evaluation'),
}


def read_rows(path):
    with path.open(encoding='utf-8') as stream:
        yield from map(json.loads, stream)


def load_product(kind, snapshot):
    base_dir, filename, purpose = COMPONENTS[kind]
    version_dir = ROOT / base_dir / snapshot
    uploaded = version_dir / 'manifest.json'
    manifest = json.loads(uploaded.read_text())
    outputs = {ref['path']: ref for ref in manifest['outputs']}
    path = (version_dir / filename).relative_to(ROOT).as_posix()
    report = (version_dir / 'report.json').relative_to(ROOT).as_posix()
    if path not in outputs or report not in outputs:
        raise ValueError('required product missing from frozen manifest')
    for ref in outputs.values():
        if not (ROOT / ref['path']).resolve().is_relative_to(version_dir):
            raise ValueError('product file lies outside its snapshot')
        verify_binding(ROOT, ref)
    return dict(snapshot=snapshot, manifest=binding(ROOT, uploaded), data=outputs[path],
                report=outputs[report], purpose=purpose)


def observe(parts):
    data = {kind: ROOT / part['data']['path'] for kind, part in parts.items()}
    reports = {kind: json.loads((ROOT / part['report']['path']).read_text()) for kind, part in parts.items()}
    families, questions, counts = {}, {}, Counter()

    def register(group, split, role):
        if not group or split not in ('train', 'dev', 'test'):
            raise ValueError('invalid source family or split')
        prior = families.setdefault(group, split)
        if split != prior:
            raise ValueError(f'cross-split source family in {role}')

    def record_question(question, split, role):
        key = question_key(question)
        if not key:
            raise ValueError('empty question in ' + role)
        if questions.setdefault(key, split) != split:
            raise ValueError('normalized question cross-split overlap in ' + role)
        return key

    identifiers, checksums = set(), set()
    r1_rows = {}
    for row in read_rows(data['r1']):
        cid, checksum = row['chunk_id'], row['text_sha256']
        if (cid in identifiers or checksum in checksums or text_hash(row['text']) != checksum
                or row['split'] != 'train' or row['formal_R1_qualified'] is not False
                or row['intended_use'] != 'local_research_reference'):
            raise ValueError('duplicate, altered or out-of-scope R1 reference')
        identifiers.add(cid)
        checksums.add(checksum)
        r1_rows[cid] = row
        register(row['source_family'], row['split'], 'r1')
    index = ShardedBM25Index(data['r1'].parent / 'index')
    try:
        actual = [cid for connection in index._connections() for (cid,) in connection.execute('SELECT chunk_id FROM docs')]
        if len(actual) != len(identifiers) or set(actual) != identifiers:
            raise ValueError('R1 physical index coverage mismatch')
    finally:
        index.close()
    counts['r1'] = len(identifiers)

    r2_dir = data['r2'].parent
    r2_queries = list(read_rows(r2_dir / 'query-coverage.jsonl'))
    queries = {}
    for record in r2_queries:
        q = record['query']
        if q['query_id'] in queries or q['split'] not in ('dev', 'test'):
            raise ValueError('invalid R2 query identity')
        queries[q['query_id']] = q['split']
        record_question(q['question'], q['split'], 'r2')
    r2_evidence = {}
    for row in read_rows(r2_dir / 'evidence.jsonl'):
        cid = row['chunk_id']
        if cid in r2_evidence or text_hash(row['text']) != row['text_sha256'] or row['split'] not in ('dev', 'test'):
            raise ValueError('invalid R2 original evidence')
        r2_evidence[cid] = row
    seen_qrels = set()
    for row in read_rows(data['r2']):
        pair = row['query_id'], row['chunk_id']
        record = r2_evidence[row['chunk_id']]
        split = row['split']
        if (pair in seen_qrels or queries[row['query_id']] != split or record['split'] != split
                or row['source_family'] != record['source_family'] or row['grade'] not in (0, 1, 2)
                or row['judgments']['formal_R2_eligible'] is not False):
            raise ValueError('invalid R2 qrel ownership')
        seen_qrels.add(pair)
        register(row['source_family'], split, 'r2')
    counts['r2'] = len(seen_qrels)

    seen_qa = set()
    for row in read_rows(data['r3']):
        sample = row['sample_id']
        context = row['context']
        if (sample in seen_qa or row['split'] != 'train' or context['split'] != 'train'
                or context['source_family'] != row['source_family'] or row['formal_R3_qualified'] is not False
                or digest({k:v for k,v in row.items() if k != 'sample_sha256'}) != row['sample_sha256']
                or text_hash(context['text']) != context['text_sha256']):
            raise ValueError('invalid R3 research QA ownership')
        seen_qa.add(sample)
        register(row['source_family'], 'train', 'r3')
        record_question(row['messages'][1]['content'].partition('\n证据：')[0], 'train', 'r3')
    counts['r3'] = len(seen_qa)

    seen_test, pesticide = set(), 0
    dimensions = set()
    for row in read_rows(data['r4']):
        item = row['item_id']
        if (item in seen_test or row['split'] != 'test' or row['formal_R4_qualified'] is not False
                or row_hash(row) != row['row_sha256']):
            raise ValueError('invalid R4 held-out candidate row')
        seen_test.add(item)
        register(row['source_family'], 'test', 'r4')
        record_question(row['question'], 'test', 'r4')
        if row['pesticide_safety']:
            pesticide += 1
            dimensions.update(row['dimensions'])
        else:
            dimensions.update(row['labels'])
    counts['r4'] = len(seen_test)
    expected = {'r1': reports['r1']['references'], 'r2': reports['r2']['model_qrels'],
                'r3': reports['r3']['research_candidates'], 'r4': reports['r4']['model_candidates']}
    if counts != expected or len(queries) != reports['r2']['queries']:
        raise ValueError('component counts differ from physical data')
    if not all(r.get('all_rows_loaded') is True for r in reports.values()):
        raise ValueError('component with no verified reload')
    return dict(counts=dict(counts), retrieval_questions=len(queries), pesticide_candidates=pesticide,
                dimensions=sorted(dimensions & {'fact_entity','numeric_unit','condition_timeliness','evidence_citation'}),
                source_families=len(families), independent_semantic_calibration=False,
                formal_qualified=dict(r1=0, r2=0, r3=0, r4=0), formal_hit_at_5=None, formal_grounding_rate=None,
                all_products_loaded=True, exact_question_cross_split_conflicts=0,
                source_family_cross_split_conflicts=0)


def build(args):
    parts = {kind: load_product(kind, getattr(args, kind)) for kind in COMPONENTS}
    checks = observe(parts)
    out = OUTPUT / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('immutable candidate bundle exists')
        card = dict(
            version=VERSION, at=now(), preparation_complete=False, checks=checks,
            purpose='Local research candidate review, source lookup and held-out annotation support.',
            limitations=[
                'R1 quantity below the original minimum of 1,000,000 validated knowledge pieces.',
                'R2 model judgments require independent relevance and answerability calibration.',
                'R3 quantity below 20,000 calibrated evidence QA and independent grounding measurement is pending.',
                'R4 quantity and formal gold requirements need completion. Historical UK notices retain their original dates.',
                'Cross-language semantic duplication and source waves beyond the sealed evidence audits remain pending.',
            ])
        atomic_json(out / 'data-card.json', card)
        manifest = out / 'manifest.json'
        atomic_json(manifest, dict(version=VERSION, products=parts, data_card=binding(ROOT, out / 'data-card.json'),
                                  producer=binding(ROOT, Path(__file__))))
        if PIPELINE.is_file():
            state = PipelineState(PIPELINE)
            try:
                state.set('final_bundle', 'partial_candidate_release_verified', dict(
                    manifest=binding(ROOT, manifest), summary=checks))
            finally:
                state.close()
    return checks


def verify(snapshot):
    out = OUTPUT / snapshot
    manifest = json.loads((out / 'manifest.json').read_text())
    if manifest['version'] != VERSION:
        raise ValueError('unknown candidate bundle version')
    verify_binding(ROOT, manifest['data_card'])
    verify_binding(ROOT, manifest['producer'])
    parts = {kind: load_product(kind, ref['snapshot']) for kind, ref in manifest['products'].items()}
    if parts != manifest['products']:
        raise ValueError('component bindings differ from the sealed bundle')
    checks = observe(parts)
    if checks != json.loads((out / 'data-card.json').read_text())['checks']:
        raise ValueError('replayed candidate data card differs')
    return checks


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    create = actions.add_parser('build')
    check = actions.add_parser('verify')
    create.add_argument('--snapshot', required=True)
    check.add_argument('--snapshot', required=True)
    for kind in COMPONENTS:
        create.add_argument('--'+kind, required=True)
    options = parser.parse_args()
    names = [options.snapshot] + ([getattr(options, kind) for kind in COMPONENTS] if options.action == 'build' else [])
    if not all(re.fullmatch('[a-z0-9-]{3,90}', name) for name in names):
        parser.error('invalid snapshot name')
    print(json.dumps(build(options) if options.action == 'build' else verify(options.snapshot), ensure_ascii=False))
