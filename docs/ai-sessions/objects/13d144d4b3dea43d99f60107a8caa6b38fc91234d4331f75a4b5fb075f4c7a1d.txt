"""Route replayed AGRIS DOIs against audited local work and evaluation boundaries."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

import replay_r1_agris_sources as agris

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT = agris.ROOT
INTERIM = ROOT / 'data/interim'
OUTPUT = agris.PROCESSED / 'r1-agris-doi-routing'


def build(out, replay_root, audit_run):
    replay = replay_root / 'manifest.json'
    inventory = agris.INVENTORY / audit_run / 'manifest.json'
    audit = INTERIM / audit_run / '_manifest.json'
    metadata = agris.read(replay_root / 'report.json')
    members = agris.contained_ref(replay, 'outputs', 'replay.sqlite')
    report = agris.contained_ref(replay, 'outputs', 'report.json')
    refs = [members, report, agris.contained_ref(inventory, 'outputs', 'inventory.sqlite'),
            agris.contained_ref(audit, 'outputs', '_audit.sqlite'),
            *(binding(ROOT, path) for path in (Path(__file__), replay, inventory, audit))]
    for ref in refs:
        verify_binding(ROOT, ref)
    files = [ROOT / ref['path'] for ref in refs[:4]]
    counts = Counter()
    queue = out / 'worklist.txt'
    decisions = out / 'doi-routing.jsonl'
    with closing(sqlite3.connect(':memory:', uri=True)) as db:
        for alias, path in zip(('agris', 'inventory', 'audit'), (files[0], files[2], files[3])):
            db.execute(f'ATTACH DATABASE ? AS {alias}', (path.as_uri() + '?mode=ro',))
        db.executescript("""
            CREATE TEMP TABLE requested AS SELECT doi,count(*) families FROM agris.discovery GROUP BY doi;
            CREATE UNIQUE INDEX requested_doi ON requested(doi);
            CREATE TEMP TABLE boundaries AS
                SELECT r.doi,max(o.split IN ('dev','test') OR o.reserved=1) held_out,
                       max(CASE WHEN i.publisher='pmc' AND i.disposition='semantic_review_pending' THEN 1 ELSE 0 END) pmc
                FROM audit.observations o JOIN requested r ON r.doi=o.doi
                LEFT JOIN inventory.items i ON i.origin=o.origin AND i.chunk=o.chunk GROUP BY r.doi;
            CREATE UNIQUE INDEX boundary_doi ON boundaries(doi);
        """)
        with queue.open('w', encoding='utf-8') as worklist, decisions.open('w', encoding='utf-8') as routing:
            for doi, families, held_out, pmc in db.execute('''SELECT r.doi,r.families,b.held_out,b.pmc FROM requested r
                                                             LEFT JOIN boundaries b USING(doi) ORDER BY r.doi'''):
                if held_out:
                    route = 'frozen_evaluation_related'
                elif pmc:
                    route = 'local_pmc_candidate_present'
                else:
                    route = 'lookup_open_fulltext_metadata'
                    worklist.write(doi + '\n')
                counts[route] += 1
                routing.write(json.dumps(dict(doi=doi, agris_source_families=families, route=route,
                                              article_permission_inferred=False)) + '\n')
    with queue.open(encoding='utf-8') as worklist, decisions.open(encoding='utf-8') as routing:
        reloaded = Counter(json.loads(line)['route'] for line in routing)
        if (not metadata['all_rows_loaded'] or sum(counts.values()) != metadata['discovery_dois']
                or counts != reloaded or sum(1 for _ in worklist) != counts['lookup_open_fulltext_metadata']):
            raise ValueError('AGRIS DOI routing or its verified reload differs')
    summary = dict(at=now(), scope='Discovery only; local candidates and future lookup still require article permission.',
                   counts=counts, replay=replay_root.name, audit=audit_run, all_rows_loaded=True, network_requests=0)
    atomic_json(out / 'report.json', summary)
    atomic_json(out / 'manifest.json', dict(inputs=refs,
                outputs=[binding(ROOT, file) for file in (queue, decisions, out / 'report.json')]))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('replay', 'audit', 'run-id'):
        parser.add_argument('--' + field, required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.replay, args.audit, args.run_id)):
        parser.error('invalid run ID')
    out = OUTPUT / args.run_id
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            raise FileExistsError('AGRIS DOI routing publication is immutable')
        print(json.dumps(build(out, agris.BASE_DIR / args.replay, args.audit), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
