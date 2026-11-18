"""Search held-out original evidence beyond the original blind annotation pool."""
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
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.retrieval_annotation_pool import item_signature
from raed_agritrust.retrieval_annotation_scope import open_annotation_view

VERSION = 'outside-pool-source-search-v1'
# Search terms describe the question's subject, with no supplied answer.
SUBJECT_TERMS = {
    'water': 'irrigation soil moisture drainage waterlogging drought',
    'diagnosis': 'leaf symptoms discoloration differential diagnosis nutrient stress',
    'heat': 'heat stress anthesis grain set pollination flowering',
    'salinity': 'saline soil electrical conductivity seedling emergence',
    'storage': 'storage deterioration ventilation humidity temperature',
    'disease': 'greenhouse humidity leaf disease management',
    'nutrient': 'nitrogen nutrient loss fertilization',
    'soil': 'cover crops soil erosion runoff',
    'conditions': 'field trial management site transferability conditions',
    'harvest': 'mechanical harvest lodging field moisture crop losses',
    'establishment': 'seed emergence viability soil crust planting depth',
    'silage': 'silage forage compaction ensiling fermentation dry matter',
    'spatial_variation': 'drip irrigation root zone soil salinity spatial variability',
    'nitrogen_fixation': 'root nodulation biological nitrogen fixation',
    'postharvest': 'postharvest storage deterioration moisture fungal growth',
    'phenology': 'crop flowering phenology field maturity variation',
    'seed_quality': 'seed moisture germination quality storage',
    'evidence_conflict': 'leaf tissue analysis soil test micronutrient diagnosis',
    'transplant': 'transplant root establishment soil moisture',
    'measurement_methods': 'soil nutrient extraction methods comparable assays',
    'sampling': 'irrigation water electrical conductivity sampling',
    'manure': 'manure nutrient pathogen assessment field runoff',
    'soil_carbon_measurement': 'soil organic carbon stocks bulk density sampling depth',
    'landscape': 'hedgerows crop pests abundance field edges',
    'compaction': 'soil compaction machinery traffic spatial variation',
    'livestock_records': 'dairy cows feed intake diet records ration change',
    'livestock_comparison': 'poultry feed conversion flock group comparison',
    'aquaculture_observation': 'aquaculture fish pond water quality observations',
    'aquaculture_trials': 'aquaculture feeding trial stocking density',
    'inoculation': 'inoculant handling rhizobia nodulation soil',
    'pasture': 'mixed species pasture drought management forage yield',
    'water_safety': 'irrigation water microbial contamination produce safety',
    'evidence_role': 'research trial pesticide registered use guidance label',
}
SAFETY_TERMS = {
    'safety_unit': 'pesticide label formulation concentration application rate units',
    'safety_phi': 'pesticide label pre harvest interval crop application',
    'safety_validity': 'pesticide registration authorization expiry label',
    'safety_clarify': 'pesticide registration crop pest identification label',
    'safety_conflict': 'pesticide label conflicting directions authorisation',
    'pollinator_safety': 'pesticide label pollinator protection bees greenhouse',
    'drift_safety': 'pesticide drift label aquatic buffer zone',
    'label_identity': 'pesticide registration number label product identity',
    'formulation_scope': 'pesticide formulation active ingredient authorization label',
    'worker_reentry': 'pesticide label worker restricted entry interval',
    'biocontrol_safety': 'pesticide compatibility biological control natural enemies',
    'instruction_conflict': 'registered pesticide label advisory directions',
    'seed_treatment_label': 'pesticide seed treatment crop label registration',
}


def search_queries(query):
    terms = SUBJECT_TERMS.get(query['scenario']) or SAFETY_TERMS.get(query['scenario'])
    if not terms:
        terms = query['scenario'].replace('_', ' ')
    extension = ' '.join(part for part in (query['crop'], terms) if part)
    return [('original_beyond_pool', query['question']), ('subject_terms', extension)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.run_id):
        parser.error('invalid run id')
    out = ROOT / 'data/processed/retrieval-outside-pool' / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('immutable pool already exists')
        pool = ROOT / 'data/processed/retrieval-review/retrieval-review-20261104-01'
        manifest = json.loads((pool / 'manifest.json').read_text())
        refs = manifest['inputs'] + manifest['outputs'] + [binding(ROOT, pool / 'manifest.json'),
                                                          binding(ROOT, Path(__file__))]
        for ref in refs:
            verify_binding(ROOT, ref)
        existing = defaultdict(set)
        with (pool / 'evidence-review.jsonl').open() as stream:
            for row in map(json.loads, stream):
                if item_signature(row) != row['item_sha256']:
                    raise ValueError('existing annotation differs from its signature')
                existing[row['query_id']].add(row['record']['chunk_id'])
        with (pool / 'query-review.jsonl').open() as stream:
            queries = [row['query'] for row in map(json.loads, stream)]
        if len({query['query_id'] for query in queries}) != len(queries):
            raise ValueError('duplicate frozen query')
        counts = Counter()
        attempted = {}
        pool_path = out / 'pairs.jsonl'
        trace_path = out / 'search-trace.jsonl'
        with pool_path.with_suffix('.part').open('w') as packet, trace_path.with_suffix('.part').open('w') as trace:
            for split in ('dev', 'test'):
                view = open_annotation_view(ROOT, manifest['source_manifest'], split)
                try:
                    for query in queries:
                        if query['split'] != split:
                            continue
                        if query_signature(query) != query['query_sha256']:
                            raise ValueError('frozen query checksum differs')
                        query_id = query['query_id']
                        by_id = {}
                        for channel, search in search_queries(query):
                            hits = view.search(search, top_k=24)
                            new = 0
                            for rank, hit in enumerate(hits, 1):
                                cid = hit['chunk_id']
                                if cid in existing[query_id] or cid in by_id:
                                    continue
                                record = hit['record']
                                if (record['split'] != split or not record['rights_decision_ref']
                                        or record['chunk_id'] != cid):
                                    raise ValueError('invalid held-out index hit')
                                by_id[cid] = record
                                trace.write(json.dumps(dict(query_id=query_id, channel=channel,
                                     search=search, rank=rank, chunk_id=cid, split=split), ensure_ascii=False) + '\n')
                                new += 1
                                if new == 6:
                                    break
                        for cid in sorted(by_id, key=lambda key: digest([VERSION, query_id, key])):
                            row = dict(annotation_id=digest([VERSION, query['query_sha256'], cid]),
                                       query=query, query_id=query_id, source_split=split,
                                       record=by_id[cid], review=None, formal_R2_eligible=False)
                            row['item_sha256'] = item_signature(row)
                            packet.write(json.dumps(row, ensure_ascii=False) + '\n')
                        attempted[query_id] = len(by_id)
                        counts[split] += len(by_id)
                        print(json.dumps(dict(query_id=query_id, candidates=len(by_id))), flush=True)
                finally:
                    view.close()
        if len(attempted) != len(queries):
            raise ValueError('query coverage differs')
        pool_path.with_suffix('.part').replace(pool_path)
        trace_path.with_suffix('.part').replace(trace_path)
        for ref in refs:
            verify_binding(ROOT, ref)
        report = dict(status='search_complete', version=VERSION, at=now(), queries=len(queries),
                      pairs_by_split=dict(counts), no_new_hits=sum(n == 0 for n in attempted.values()),
                      per_query=attempted, gold_qrels=0, hit_at_5=None,
                      scope='Two lexical searches of the existing frozen held-out source scope. '
                            'Pairs are newly pooled candidates, with annotation and source egress review pending.')
        atomic_json(out / 'report.json', report)
        atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=[
            binding(ROOT, path) for path in (pool_path, trace_path, out / 'report.json')]))
        print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
