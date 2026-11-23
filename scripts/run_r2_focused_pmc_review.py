"""Assemble and blind-review topic-focused original R2 evidence."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import subprocess
import sys

import run_retrieval_pmc_expansion as base

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index, build_sharded_index
from raed_agritrust.consultation_queries import query_signature
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState
from raed_agritrust.retrieval_annotation_pool import item_signature

ROOT, BASE = base.ROOT, base.BASE
TAG = 'r2-focused-pmc-w011-20261123-01'
PRIOR = 'retrieval-pmc-expansion-20261122-01'
AUDIT = ROOT / 'data/interim/preparation-leakage-pmc-w011'
GAPS = BASE / 'r2-source-gaps' / PRIOR
POOL = BASE / 'retrieval-outside-pool' / TAG
VERSION = 'r2-focused-pmc-source-pooling-v1'
CROP_TERMS = {
    'rice': r'rice|oryza', 'wheat': r'wheat|triticum', 'maize': r'maize|corn|zea mays',
    'cotton': r'cotton|gossypium', 'potato': r'potato|solanum tuberosum', 'soybean': r'soybean|glycine max',
    'tomato': r'tomato|solanum lycopersicum', 'rapeseed': r'rapeseed|canola|brassica napus',
    'apple': r'apple|malus', 'peanut': r'peanut|groundnut|arachis', 'grape': r'grape|vineyard|vitis',
    'barley': r'barley|hordeum', 'oat': r'oat|avena', 'cassava': r'cassava|manihot',
    'banana': r'banana|musa', 'sorghum': r'sorghum', 'coffee': r'coffee|coffea',
    'cocoa': r'cocoa|cacao', 'sunflower': r'sunflower|helianthus', 'chickpea': r'chickpea|cicer',
    'lentil': r'lentil|lens culinaris', 'olive': r'olive|olea', 'citrus': r'citrus|orange|mandarin',
}
FOCUS = {
    'consult-dev-001': ('waterlogging flooding tillering soil drainage', r'tillering|flooding|waterlog', r'drain|duration|depth'),
    'consult-dev-002': ('nitrogen deficiency waterlogging chlorophyll leaves yellow chlorosis',
                        r'waterlog|flood', r'nitrogen|chlorosis'),
    'consult-dev-007': ('orchard soil water irrigation management soil moisture matric potential',
                        r'orchard|malus', r'water potential|soil moisture|irrigat'),
    'consult-dev-013': ('wheat anthesis water stress irrigation soil moisture rainfall',
                        r'anthesis|flower', r'irrigat|drought|water deficit'),
    'consult-dev-015': ('rice blast foliar lesions leaf symptoms disease diagnosis nutrient deficiency',
                        r'blast|pyricularia|magnaporthe', r'symptom|lesion|nutrient'),
    'consult-dev-017': ('potato tuber storage relative humidity ventilation rot', r'storage|postharvest',
                        r'rot|humidity|ventilat'),
    'heat': ('maize heat anthesis pollen silk fertilization kernel set', r'anthesis|flower|pollen|silk',
             r'heat|high temperature|thermal'),
    'silage': ('maize silage packing density dry matter fermentation chop ensiling',
               r'ensil|silage', r'packing|compaction|chop|dry matter'),
    'harvest': ('rice lodging mechanical harvest grain moisture field losses', r'harvest|thresh',
                r'lodg|loss|moisture'),
    'postharvest': ('postharvest storage deterioration harvest batch fungi mold',
                    r'postharvest|storage', r'deteriorat|moisture|spoil|fung|batch'),
    'trial_design': ('randomized complete block design field management replication controls',
                     r'block|random', r'replicat|control'),
    'forage_sampling': ('forage quality laboratory sample forage preservation representative',
                        r'sampl', r'forage|hay|silage'),
    'forage_safety': ('oat forage nitrate sampling measurement dry matter feed livestock',
                      r'nitrate|nitrate nitrogen', r'forage|hay|feed'),
    'measurement_methods': ('soil nutrient extractants soil tests phosphorus Olsen Bray Mehlich comparison',
                            r'extract|mehlich|olsen|bray', r'test|compar|phosphorus'),
    'management_tradeoff': ('slope mulch runoff soil erosion tillage machinery field operations',
                            r'erosion|runoff', r'mulch|cover|tillage'),
    'livestock_records': ('dairy herd feed intake ration changes monitoring dry matter feeding records',
                          r'feed intake|dry matter intake', r'ration|batch|herd|diet'),
    'measurement_validation': ('produce grading machine vision external validation farms classification performance',
                               r'grading|classification', r'validation|dataset|farm'),
    'causal_evidence': ('microbial inoculant crop yield field trial randomization controls replicate missing',
                        r'inocul|microbial', r'control|random|replicat'),
    'production_system_transfer': ('greenhouse open field comparative cultivation validation',
                                   r'greenhouse|protected cultivation', r'open field|field condition'),
    'nitrogen_fixation': ('soybean root nodule pink leghemoglobin effective nitrogen fixation rhizobium',
                          r'nodul', r'leghemoglobin|nitrogen fix|pink'),
    'evidence_conflict': ('grapevine leaf tissue soil micronutrient nutrient analysis deficiency',
                          r'tissue|foliar|leaf', r'micronutrient|nutrient|soil'),
    'pollination': ('sunflower pollinator distance habitat seed set observations', r'pollinat',
                    r'seed set|distance|habitat'),
    'quality': ('olive harvest fruit ripeness oil quality harvest date maturity', r'harvest|ripen',
                r'quality|phenol|acidity|maturity'),
    'transferability': ('coffee shade management altitude elevation experiment field climate', r'shade',
                        r'altitude|elevation'),
    'seasonal_conditions': ('lentil genotype yield trials seasonal precipitation rainfall heterogeneity',
                            r'rainfall|precipitation|season', r'yield|trial|cultivar'),
    'trial_records': ('cocoa canopy pruning black pod disease pressure field trial', r'prun|canopy',
                      r'disease|phytophthora|black pod'),
    'water_safety': ('irrigation water microbial monitoring fresh produce risk field contamination', r'irrigat',
                     r'microbial|pathogen|contaminat|indicator'),
}


def focus(gap, query):
    chosen = FOCUS.get(gap['query_id']) or FOCUS.get(gap['scenario'])
    if chosen:
        terms, *required = chosen
    else:
        terms = base.outside.search_queries(query)[-1][1]
        required = [term for term in re.findall('[a-z]{5,}', terms.lower()) if term != query.get('crop')][:3]
    return terms, required, CROP_TERMS.get(query.get('crop'))


def collect_prior(refs):
    previous = defaultdict(set)
    for directory, filename in [(p, f) for _, p, f, _ in base.publisher.POOLS] + [
            (BASE / 'retrieval-outside-pool' / PRIOR, 'pairs.jsonl')]:
        refs.extend(base.verified_outputs(directory / 'manifest.json'))
        for pair in base.publisher.read_rows(directory / filename):
            if pair['item_sha256'] != item_signature(pair):
                raise ValueError('earlier pair signature differs')
            previous[pair['query_id']].add(pair['record']['chunk_id'])
    return previous


def rank_candidates(index, available, gap, query, previous):
    terms, required, crop = focus(gap, query)
    hits = index.search(' '.join(part for part in (query.get('crop'), terms) if part), top_k=100)
    candidates = []
    for hit in hits:
        cid = hit.chunk_id
        if cid in previous:
            continue
        row = available[cid]
        title = ' '.join(row.get('title_path') or [])
        text = row['text']
        crop_title = bool(crop and re.search(r'\b(?:' + crop + r')\b', title, re.I))
        crop_text = bool(crop and re.search(r'\b(?:' + crop + r')\b', text, re.I))
        topic_text = sum(bool(re.search(pattern, text, re.I)) for pattern in required)
        topic_title = sum(bool(re.search(pattern, title, re.I)) for pattern in required)
        if (crop and not (crop_title or crop_text)) or not topic_text:
            continue
        rank = (crop_title, topic_text, topic_title, hit.score)
        candidates.append((rank, row))
    candidates.sort(key=lambda item: (item[0], item[1]['chunk_id']), reverse=True)
    families, selected = set(), []
    for rank, row in candidates:
        if row['source_family'] in families:
            continue
        selected.append((rank, row))
        families.add(row['source_family'])
        if len(selected) == 4:
            break
    return selected


def build_pool():
    manifest = POOL / 'manifest.json'
    if manifest.is_file():
        base.verified_outputs(manifest)
        return
    POOL.mkdir(parents=True, exist_ok=True)
    refs = [binding(ROOT, Path(__file__))]
    local, sources, membership, last = base.load_audit(AUDIT)
    refs.extend(local)
    refs.extend(base.verified_outputs(GAPS / 'manifest.json'))
    previous = collect_prior(refs)
    train, training = base.source_scope.training_keys()
    refs.extend([training['inputs'], training['prior_sources']])
    records, exclusions = base.holdout_sources(sources, membership, train, refs)
    query_path = BASE / 'consultation-queries/consultation-queries-20261104-01/queries.jsonl'
    refs.append(binding(ROOT, query_path))
    by_query = base.publisher.read_unique(query_path, 'query_id')
    gaps = [gap for gap in base.publisher.read_rows(GAPS / 'acquisition-queue.jsonl') if not gap['pesticide_safety']]
    found, counts = set(), Counter()
    with (POOL / 'pairs.jsonl').open('w') as pairs, (POOL / 'search-trace.jsonl').open('w') as trace:
        for split, available in records.items():
            path = POOL / f'{split}-source-corpus.jsonl'
            with path.open('w') as corpus:
                for row in available.values():
                    corpus.write(json.dumps(row, ensure_ascii=False) + '\n')
            index_path = POOL / f'{split}-index'
            build_sharded_index(path, index_path, corpus_sha256=binding(ROOT, path)['sha256'],
                                n_shards=4, log=lambda value: None)
            index = ShardedBM25Index(index_path)
            try:
                if index.n_docs != len(available):
                    raise ValueError('focused index coverage differs')
                for gap in (g for g in gaps if g['split'] == split):
                    qid = gap['query_id']
                    query = by_query[qid]
                    if query_signature(query) != gap['question_sha256'] or query['split'] != split:
                        raise ValueError('frozen question changed')
                    ranked = rank_candidates(index, available, gap, query, previous[qid])
                    if ranked:
                        found.add(qid)
                    for score, record in ranked:
                        pair = dict(annotation_id=digest([VERSION, query['query_sha256'], record['chunk_id']]),
                                    query=query, query_id=qid, source_split=split, record=record, review=None,
                                    formal_R2_eligible=False)
                        pair['item_sha256'] = item_signature(pair)
                        pairs.write(json.dumps(pair, ensure_ascii=False) + '\n')
                        trace.write(json.dumps(dict(query_id=qid, chunk_id=record['chunk_id'], admission_score=score)) + '\n')
                        counts[split] += 1
            finally:
                index.close()
    for ref in refs:
        verify_binding(ROOT, ref)
    report = dict(version=VERSION, at=now(), pairs_by_split=counts, through_wave=last,
                  gaps=len(gaps), questions_with_new_candidates=len(found), source_exclusions=exclusions,
                  indexed_source_passages={s: len(rows) for s, rows in records.items()},
                  unmatched=sorted({gap['query_id'] for gap in gaps} - found), hit_at_5=None)
    atomic_json(POOL / 'report.json', report)
    atomic_json(manifest, dict(inputs=refs, outputs=[binding(ROOT, p) for p in sorted(POOL.rglob('*')) if p.is_file()]))
    print(json.dumps(report), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review', action='store_true')
    args = parser.parse_args()
    if args.review:
        base.reviewer.prepare = lambda out: base.prepare_review(out, POOL)
        sys.argv = [str(Path(base.reviewer.__file__)), '--run-id', TAG]
        base.reviewer.main()
        return
    interim = ROOT / 'data/interim' / TAG
    worker = BASE / 'codex-retrieval-review' / TAG
    out = BASE / 'r2-model-review-bundles' / TAG
    with lease(interim / '_controller.lock'):
        build_pool()
        if not (worker / 'manifest.json').is_file():
            subprocess.run([sys.executable, '-u', str(Path(__file__)), '--review'], cwd=ROOT, check=True)
        base.publisher.POOLS += (('pmc-holdout', BASE / 'retrieval-outside-pool' / PRIOR,
              'pairs.jsonl', BASE / 'codex-retrieval-review' / PRIOR),)
        report = base.publish(POOL, worker, AUDIT, out)
        state = PipelineState(ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_pipeline.sqlite')
        try:
            state.set('r2_release', 'partial_candidate_release_verified', dict(
                summary=report, manifest=binding(ROOT, out / 'manifest.json')))
        finally:
            state.close()
        print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
