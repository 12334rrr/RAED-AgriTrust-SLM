"""Publish the follow-up while retaining the previous worker's frozen inputs."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import run_r4_pmc_followup as frozen

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.contract import question_key
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT, AUDIT, EXCLUSIONS = frozen.ROOT, frozen.AUDIT, frozen.EXCLUSIONS
VERSION = 'r4-pmc-followup-merge-v2'


def merge(worker, out):
    with lease(out / 'worker.lock'):
        inspect = frozen.holdout.verified_outputs
        manifest = out / 'manifest.json'
        if manifest.is_file():
            inspect(manifest)
            return json.loads((out / 'report.json').read_text())
        addition = out / '_followup'
        addition.mkdir(exist_ok=True)
        release = frozen.r4_release
        release.AUDIT, release.EXCLUSIONS = AUDIT, EXCLUSIONS
        if not (addition / 'manifest.json').is_file():
            release.build(worker, addition)
        refs = [binding(ROOT, Path(__file__)), *inspect(AUDIT / '_manifest.json')]
        refs += inspect(frozen.OLD / 'manifest.json') + inspect(addition / 'manifest.json')
        ids, questions, families = set(), set(), set()
        dimensions, products, excluded = Counter(), Counter(), Counter()
        sqlfile = (AUDIT / '_audit.sqlite').as_uri() + '?mode=ro'
        with closing(sqlite3.connect(sqlfile, uri=True)) as db, (out / 'items.jsonl').open('w') as stream:
            db.executescript("""CREATE TEMP TABLE release_keys AS
               SELECT o.origin,o.item,o.family,o.split,o.exact,d.verdict
               FROM observations o JOIN disposition d USING(n) WHERE o.split='test';
               CREATE INDEX release_lookup ON release_keys(origin,item);""")
            for directory in (frozen.OLD, addition):
                for row in frozen.r4_pool.read_jsonl(directory / 'items.jsonl'):
                    labels = release.validate_record(row)
                    verdict = release.check_disposition(db, row)
                    key = question_key(row['question'])
                    if verdict != frozen.holdout.CLEAR:
                        excluded[verdict] += 1
                        continue
                    if row['item_id'] in ids or key in questions:
                        excluded['same_item_or_normalized_question'] += 1
                        continue
                    ids.add(row['item_id'])
                    questions.add(key)
                    families.add(row['source_family'])
                    dimensions.update(label for label in labels if label in frozen.r4_pool.DIMENSIONS)
                    products['historical_pesticide' if row['pesticide_safety'] else 'ordinary'] += 1
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        with (out / 'items.jsonl').open() as stream:
            if {json.loads(line)['item_id'] for line in stream} != ids:
                raise ValueError('R4 merge does not reload completely')
        report = dict(version=VERSION, at=now(), all_rows_loaded=True, model_candidates=len(ids),
                      dimensions=dimensions, products=products, source_families=len(families),
                      merge_exclusions=excluded, formal_R4_qualified=0, expert_gold_verified=False,
                      scope='Historical official notices and held-out agricultural research candidates.')
        atomic_json(out / 'report.json', report)
        atomic_json(manifest, dict(inputs=list({ref['path']: ref for ref in refs}.values()),
                    outputs=[binding(ROOT, out / name) for name in ('items.jsonl', 'report.json')]))
        return report


if __name__ == '__main__':
    frozen.merge = merge
    frozen.main()
