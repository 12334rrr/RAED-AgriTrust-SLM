"""Build and review new held-out R4 material and merge it with the prior release."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

import prepare_r4_general_pool as r4_pool
import publish_r4_model_candidate_bundle as r4_release
import run_retrieval_pmc_expansion as holdout

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, question_key
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

ROOT = r4_pool.ROOT
BASE = ROOT / 'data/processed'
VERSIONS = ROOT / 'data/eval/r4-model-candidate-bundles'
OLD = VERSIONS / 'r4-model-candidates-20261118-02'
OLD_POOL = BASE / 'r4-general-pool/r4-general-pool-20261118-01'
AUDIT = ROOT / 'data/interim/preparation-leakage-pmc-w011'
EXCLUSIONS = BASE / 'preparation-split-exclusions' / AUDIT.name
TAG = 'r4-pmc-followup-w010-w011'
PIPELINE_RUN = 'data-preparation-pipeline-20261118-03'
VERSION = 'r4-pmc-followup-v1'


def freeze_pool(out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / 'manifest.json'
    if manifest.is_file():
        holdout.verified_outputs(manifest)
        return
    refs, sources, membership, last = holdout.load_audit(AUDIT)
    if last != 11:
        raise ValueError('follow-up requires the frozen audit through wave 11')
    refs += holdout.verified_outputs(OLD_POOL / 'manifest.json')
    refs.extend(binding(ROOT, Path(module.__file__)) for module in (
        sys.modules[__name__], r4_pool, holdout))
    prior_families = {row['record']['source_family'] for row in r4_pool.read_jsonl(OLD_POOL / 'sources.jsonl')}
    train, proof = r4_pool.training_keys()
    refs.extend([proof['inputs'], proof['prior_sources']])
    fresh = {name: ref for name, ref in sources.items() if re.fullmatch(r'pmc-01[01]-quarantine', name)}
    if len(fresh) != 2:
        raise ValueError('follow-up source scope incomplete')
    records, excluded = holdout.holdout_sources(fresh, membership, train, refs)
    gate = r4_pool.SourceGate(train)
    by_dimension = defaultdict(list)
    used_spans = defaultdict(list)
    seen = defaultdict(set)
    try:
        for cid, record in sorted(records['test'].items(), key=lambda item: digest([VERSION, item[0]])):
            family = record['source_family']
            start, end = record['char_start'], record['char_end']
            section = family, record['doc_version']
            choices = sorted(set(r4_pool.DIMENSIONS) - seen[family])
            if family in prior_families:
                excluded['family_in_previous_pool'] += 1
                continue
            if not choices or any(start < right and left < end for left, right in used_spans[section]):
                excluded['family_dimension_or_original_overlap'] += 1
                continue
            reason = gate.check(record, replay_parent=False)
            if reason:
                excluded[reason] += 1
                continue
            dimension = min(choices, key=lambda value: (len(by_dimension[value]), value))
            wave = record['upstream_locator']['revision'].rsplit('-w', 1)[-1]
            if wave not in ('010', '011'):
                raise ValueError('test record provenance is outside the new waves')
            by_dimension[dimension].append(dict(id=digest([VERSION, cid, dimension]), origin='pmc-' + wave,
                        prior_item_id=None, dimension=dimension, record=record))
            used_spans[section].append((start, end))
            seen[family].add(dimension)
    finally:
        gate.close()
    refs.extend(ref for ref, _ in gate.raw.values())
    lengths = {dimension: len(by_dimension[dimension]) for dimension in r4_pool.DIMENSIONS}
    if not all(lengths.values()):
        raise ValueError('new source plan does not support all four dimensions')
    for ref in refs:
        verify_binding(ROOT, ref)
    with (out / 'sources.jsonl').open('w') as stream:
        for index in range(max(lengths.values())):
            for dimension in r4_pool.DIMENSIONS:
                if index < lengths[dimension]:
                    stream.write(json.dumps(by_dimension[dimension][index], ensure_ascii=False) + '\n')
    report = dict(version=VERSION, at=now(), source_inputs=sum(lengths.values()), dimensions=lengths,
                  source_families=sum(bool(dimensions) for dimensions in seen.values()), excluded=excluded,
                  through_wave=last, formal_R4_qualified=0)
    atomic_json(out / 'report.json', report)
    atomic_json(manifest, dict(inputs=list({ref['path']: ref for ref in refs}.values()), outputs=[
        binding(ROOT, out / name) for name in ('sources.jsonl', 'report.json')]))
    print(json.dumps(report), flush=True)


def merge(worker, out):
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            holdout.verified_outputs(out / 'manifest.json')
            return json.loads((out / 'report.json').read_text())
        scratch = out / '_followup'
        scratch.mkdir(exist_ok=True)
        r4_release.AUDIT, r4_release.EXCLUSIONS = AUDIT, EXCLUSIONS
        if not (scratch / 'manifest.json').is_file():
            r4_release.build(worker, scratch)
        refs = holdout.verified_outputs(OLD / 'manifest.json') + holdout.verified_outputs(scratch / 'manifest.json')
        refs.extend([binding(ROOT, Path(__file__)), *holdout.verified_outputs(AUDIT / '_manifest.json')])
        IDs, questions, families = set(), set(), set()
        dimensions, products, dropped = Counter(), Counter(), Counter()
        with closing(sqlite3.connect((AUDIT / '_audit.sqlite').as_uri() + '?mode=ro', uri=True)) as db, +                (out / 'items.jsonl').open('w') as stream:
            db.executescript("""CREATE TEMP TABLE release_keys AS
               SELECT o.origin,o.item,o.family,o.split,o.exact,d.verdict
               FROM observations o JOIN disposition d USING(n) WHERE o.split='test';
               CREATE INDEX release_lookup ON release_keys(origin,item);""")
            for version in (OLD, scratch):
                for row in r4_pool.read_jsonl(version / 'items.jsonl'):
                    labels = r4_release.validate_record(row)
                    verdict = r4_release.check_disposition(db, row)
                    key = question_key(row['question'])
                    if verdict != holdout.CLEAR:
                        dropped[verdict] += 1
                        continue
                    if row['item_id'] in IDs or key in questions:
                        dropped['same_item_or_normalized_question'] += 1
                        continue
                    IDs.add(row['item_id'])
                    questions.add(key)
                    families.add(row['source_family'])
                    dimensions.update(label for label in labels if label in r4_pool.DIMENSIONS)
                    products['historical_pesticide' if row['pesticide_safety'] else 'ordinary'] += 1
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        if sum(1 for _ in r4_pool.read_jsonl(out / 'items.jsonl')) != len(IDs):
            raise ValueError('R4 candidate merge did not reload completely')
        report = dict(version=VERSION, at=now(), all_rows_loaded=True, model_candidates=len(IDs),
                      dimensions=dimensions, products=products, source_families=len(families),
                      merge_exclusions=dropped, formal_R4_qualified=0, expert_gold_verified=False,
                      scope='Historical official notices and held-out agricultural research candidates.')
        atomic_json(out / 'report.json', report)
        atomic_json(out / 'manifest.json', dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                    outputs=[binding(ROOT, out / name) for name in ('items.jsonl', 'report.json')]))
        return report


def main():
    pool = BASE / 'r4-general-pool' / TAG
    worker = BASE / 'r4-general-model-review' / TAG
    out = VERSIONS / TAG
    with lease(ROOT / 'data/interim' / TAG / '_controller.lock'):
        freeze_pool(pool)
        if not (worker / 'manifest.json').is_file():
            subprocess.run([sys.executable, '-u', str(ROOT / 'scripts/run_codex_r4_general.py'),
                            '--run-id', TAG, '--pool-id', TAG, '--pipeline-run', PIPELINE_RUN],
                           cwd=ROOT, check=True)
        report = merge(worker, out)
        state = PipelineState(ROOT / 'data/interim' / PIPELINE_RUN / '_pipeline.sqlite')
        try:
            state.set('r4_release', 'partial_candidate_release_verified', dict(
                summary=report, manifest=binding(ROOT, out / 'manifest.json')))
        finally:
            state.close()
        print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
