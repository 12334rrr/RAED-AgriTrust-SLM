"""Account for R1 source candidates and materialize review queues by disposition."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.preparation_pipeline import PipelineState

VERSION = 'r1-audited-source-inventory-v1'
BASE = ROOT / 'data/processed'
WORK = ROOT / 'data/interim'
EVIDENCE = BASE / 'evidence-review/evidence-review-20261117-01'
QUEUE = BASE / 'codex-knowledge-review/codex-knowledge-20261118-01/jobs.sqlite'
TARGET = 1_000_000
CLEAR = 'no_linked_split_conflict_detected'
SCHEMA = """
BEGIN;
CREATE TABLE checkpoint(phase TEXT PRIMARY KEY);
CREATE TABLE sources(origin TEXT PRIMARY KEY, path TEXT NOT NULL, sha256 TEXT NOT NULL, expected_rows INTEGER);
CREATE TABLE items(
    ordinal INTEGER PRIMARY KEY, origin TEXT NOT NULL, chunk TEXT NOT NULL, family TEXT NOT NULL,
    publisher TEXT NOT NULL, license TEXT NOT NULL, language TEXT NOT NULL, exact TEXT NOT NULL,
    offset INTEGER NOT NULL, size INTEGER NOT NULL, line_sha TEXT NOT NULL, disposition TEXT NOT NULL,
    route TEXT NOT NULL, linked_chunk TEXT
);
CREATE UNIQUE INDEX identity ON items(origin,chunk);
CREATE TABLE lexical_links(
    left_n INTEGER, right_n INTEGER, conditions_differ INTEGER, PRIMARY KEY(left_n,right_n)
);
INSERT INTO checkpoint VALUES('schema');
COMMIT;
"""


def read(path):
    return json.loads(path.read_text())


def load_output(path, filename, refs):
    refs.append(binding(ROOT, path))
    ref = next(ref for ref in read(path)['outputs'] if Path(ref['path']).name == filename)
    verify_binding(ROOT, ref)
    refs.append(ref)
    return ref


def source_inputs(audit, refs):
    report = load_output(audit / '_manifest.json', '_report.json', refs)
    scope = read(ROOT / report['path'])
    if scope['status'] != 'audit_complete':
        raise ValueError('a complete frozen split audit is required')
    manifest = EVIDENCE / 'manifest.json'
    expected = read(EVIDENCE / 'report.json')['counts']
    load_output(manifest, 'report.json', refs)
    yield ('baseline', load_output(manifest, 'review-corpus.jsonl', refs),
           expected['await_semantic_review'], False)
    yield ('baseline-repair', load_output(manifest, 'repair.jsonl', refs),
           expected['repair_before_review'], True)
    expected_audit_inputs = {ref['path']: ref for ref in read(audit / '_manifest.json')['inputs']}
    for wave in range(1, scope['through_pmc_wave'] + 1):
        origin = f'pmc-{wave:03d}-candidates'
        path = BASE / 'pmc-continuation-screen' / f'pmc-data-screen-20261117-01-w{wave:03d}/manifest.json'
        ref = load_output(path, 'candidates.jsonl', refs)
        if expected_audit_inputs.get(ref['path']) != ref:
            raise ValueError('screen output differs from audited input')
        yield origin, ref, scope['observations_by_origin'][origin], False


def source_group(record):
    source = record['source_id']
    if source.startswith('pmc-'):
        return 'pmc'
    if 'agris' in source:
        return 'agris'
    if 'wiki' in source:
        return 'wiki'
    return source


def ingest(db, source):
    origin, ref, expected, repair = source
    previous = db.execute('SELECT path,sha256,expected_rows FROM sources WHERE origin=?', (origin,)).fetchone()
    if previous is not None:
        if previous != (ref['path'], ref['sha256'], expected):
            raise ValueError('completed inventory source changed')
        return
    db.execute('INSERT INTO sources VALUES(?,?,?,?)', (origin, ref['path'], ref['sha256'], expected))
    found = 0
    offset = 0
    with (ROOT / ref['path']).open('rb') as stream:
        for line in stream:
            found += 1
            row = json.loads(line)
            record = row['record']
            cid, family, text = record['chunk_id'], record['source_family'], record['text']
            exact = text_hash(' '.join(normalize(text).split()))
            if (not record.get('rights_decision_ref') or record['split'] != 'train'
                    or not family or not text.strip() or text_hash(text) != record['text_sha256']):
                raise ValueError('invalid frozen R1 candidate evidence')
            if origin.startswith('pmc-'):
                permission = row['permission']
                if (row['state'] != 'machine_screened_pending_semantics' or row['reasons']
                        or not row['source_span_verified'] or not row['source_math_checked']
                        or not permission['purposes']['index']['eligible']
                        or permission['decision_ref'] != record['rights_decision_ref']):
                    raise ValueError('PMC source screening differs')
            current = 'baseline' if repair else origin
            members = db.execute(
                'SELECT family,split,exact,verdict FROM audit_lookup WHERE origin=? AND chunk=?',
                (current, cid)).fetchall()
            identity = (family, record['split'], exact)
            if any(member[:3] != identity for member in members):
                disposition = 'source_identity_requires_replay'
            elif not members:
                disposition = 'source_not_in_frozen_audit'
            elif any(member[-1] != CLEAR for member in members):
                disposition = 'split_conflict'
            elif repair:
                disposition = 'repair_before_semantic_review'
            else:
                disposition = 'semantic_review_pending'
            group = source_group(record)
            license_name = record.get('license') or 'unknown'
            route = ('primary_article_permission_replay' if group == 'pmc' and license_name == 'CC-BY-4.0'
                     else 'local_review_or_egress_permission_recovery')
            db.execute('''INSERT INTO items(origin,chunk,family,publisher,license,language,exact,offset,size,
                         line_sha,disposition,route) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (origin, cid, family, group, license_name, record.get('language') or 'unresolved',
                        exact, offset, len(line), sha256(line).hexdigest(), disposition, route))
            offset += len(line)
    if (found, offset) != (expected, ref['bytes']):
        raise ValueError('source row or byte coverage differs')
    db.commit()
    print(json.dumps(dict(origin=origin, loaded=found)), flush=True)


def deduplicate(db):
    db.executescript("""
    BEGIN;
    CREATE INDEX candidate_exact ON items(exact,disposition,ordinal);
    CREATE TEMP TABLE preferred AS SELECT exact,MIN(ordinal) AS chosen FROM items
        WHERE disposition='semantic_review_pending' GROUP BY exact;
    CREATE UNIQUE INDEX preferred_exact ON preferred(exact);
    UPDATE items SET disposition='exact_duplicate', linked_chunk=(
        SELECT member.chunk FROM preferred p JOIN items member ON member.ordinal=p.chosen
        WHERE p.exact=items.exact)
      WHERE disposition='semantic_review_pending' AND ordinal<>(SELECT chosen FROM preferred p WHERE p.exact=items.exact);
    INSERT INTO lexical_links SELECT min(a.chosen,b.chosen), max(a.chosen,b.chosen), max(e.conditional_difference)
      FROM frozen.edges e JOIN frozen.observations x ON x.n=e.left_n JOIN frozen.observations y ON y.n=e.right_n
      JOIN preferred a ON a.exact=x.exact JOIN preferred b ON b.exact=y.exact
      WHERE a.chosen<>b.chosen GROUP BY 1,2;
    UPDATE items SET disposition='condition_conflict_review' WHERE ordinal IN (
      SELECT left_n FROM lexical_links WHERE conditions_differ=1
      UNION SELECT right_n FROM lexical_links WHERE conditions_differ=1);
    """)
    for left, right in db.execute('SELECT left_n,right_n FROM lexical_links WHERE conditions_differ=0 ORDER BY 1,2'):
        db.execute("""UPDATE items SET disposition='lexical_duplicate',
            linked_chunk=(SELECT chunk FROM items WHERE ordinal=?)
            WHERE ordinal=? AND disposition='semantic_review_pending'
            AND (SELECT disposition FROM items WHERE ordinal=?)='semantic_review_pending'""",
                   (left, right, left))
    db.execute("CREATE INDEX routing ON items(disposition,route)")
    db.execute("INSERT INTO checkpoint VALUES('deduplicated')")
    db.commit()


def summarize(db):
    dispositions = dict(db.execute('SELECT disposition,count(*) FROM items GROUP BY disposition'))
    coverage = dict(db.execute('SELECT origin,count(*) FROM items GROUP BY origin'))
    expected = dict(db.execute('SELECT origin,expected_rows FROM sources'))
    if coverage != expected or db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
        raise ValueError('inventory database membership differs')
    invalid = db.execute("""SELECT exact FROM items WHERE disposition='semantic_review_pending'
                         GROUP BY exact HAVING count(*)>1 LIMIT 1""").fetchone()
    invalid_links = db.execute("""SELECT 1 FROM lexical_links CROSS JOIN items a ON a.ordinal=left_n
           CROSS JOIN items b ON b.ordinal=right_n WHERE a.disposition='semantic_review_pending'
                AND b.disposition='semantic_review_pending' LIMIT 1""").fetchone()
    if invalid or invalid_links:
        raise ValueError('known duplicate or variant remains in semantic queue')
    grouped = [dict(source=group, license=lic, route=route, count=count)
               for group, lic, route, count in db.execute("""SELECT publisher,license,route,count(*) FROM items
               WHERE disposition='semantic_review_pending' GROUP BY publisher,license,route ORDER BY 4 DESC,1""")]
    return dict(observations=sum(coverage.values()), by_origin=coverage,
                dispositions=dispositions, pending_by_source_and_scope=grouped,
                lexical_relations=db.execute('SELECT count(*) FROM lexical_links').fetchone()[0])


def build(audit, out):
    refs = [binding(ROOT, Path(__file__))]
    audit_file = load_output(audit / '_manifest.json', '_audit.sqlite', refs)
    sources = list(source_inputs(audit, refs))
    work = out.with_name(out.name + '.building')
    if work.is_dir() and not (work / '_inputs.json').is_file():
        work.rename(WORK / f'_r1-inventory-interrupted-{audit.name}-{time.time_ns()}')
    work.mkdir(parents=True, exist_ok=True)
    checkpoint_file = work / '_inputs.json'
    if checkpoint_file.is_file():
        if read(checkpoint_file) != refs:
            raise ValueError('resumed inventory inputs differ from frozen files')
    else:
        atomic_json(checkpoint_file, refs)
    database = work / 'inventory.sqlite'
    with closing(sqlite3.connect(database)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='checkpoint'").fetchone():
            db.executescript(SCHEMA)
        source = (ROOT / audit_file['path']).as_uri() + '?mode=ro'
        if not db.execute("SELECT 1 FROM checkpoint WHERE phase='deduplicated'").fetchone():
            db.execute('ATTACH DATABASE ? AS frozen', (source,))
            db.executescript("""CREATE TEMP TABLE audit_lookup AS SELECT origin,chunk,family,split,exact,verdict
                FROM frozen.observations JOIN frozen.disposition USING(n)
                WHERE origin='baseline' OR origin LIKE 'pmc-%-candidates';
                CREATE INDEX audit_identity ON audit_lookup(origin,chunk);""")
            for item in sources:
                ingest(db, item)
            deduplicate(db)
        report = summarize(db)
        db.execute('ATTACH DATABASE ? AS model', (QUEUE.as_uri() + '?mode=ro',))
        report['existing_codex_states_for_retained_members'] = dict(db.execute("""
               SELECT j.state,count(*) FROM model.jobs j JOIN items i ON i.origin='baseline' AND i.chunk=j.id
               WHERE i.disposition='semantic_review_pending' GROUP BY j.state"""))
    retained = report['dispositions'].get('semantic_review_pending', 0)
    report.update(at=now(), version=VERSION, through_pmc_wave=read(audit / '_report.json')['through_pmc_wave'],
                  target=TARGET, deduplicated_candidate_ceiling=retained,
                  candidate_shortfall_before_quality_review=max(0, TARGET-retained),
                  formal_R1_qualified=0, cross_language_equivalence_measured=False,
                  scope='Index-eligible input inventory with byte-addressable original rows; '
                        'local scope or external processing evidence recorded independently.')
    for ref in refs:
        verify_binding(ROOT, ref)
    atomic_json(work / 'report.json', report)
    outputs = [dict(binding(ROOT, path), path=str((out / path.name).relative_to(ROOT)))
               for path in (database, work / 'report.json', checkpoint_file)]
    atomic_json(work / 'manifest.json', dict(version=VERSION, audit=audit.name, inputs=list({
        ref['path']: ref for ref in refs}.values()), outputs=outputs))
    work.rename(out)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-run', required=True)
    parser.add_argument('--pipeline-run', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch(r'[a-z0-9-]{3,90}', value) for value in (args.audit_run, args.pipeline_run)):
        parser.error('invalid frozen run identity')
    audit = WORK / args.audit_run
    out = BASE / 'r1-source-inventory' / args.audit_run
    with lease(WORK / args.pipeline_run / f'_r1-inventory-{args.audit_run}.lock'):
        manifest = out / 'manifest.json'
        if manifest.is_file():
            for ref in read(manifest)['outputs']:
                verify_binding(ROOT, ref)
            report = read(out / 'report.json')
        else:
            report = build(audit, out)
        state = PipelineState(WORK / args.pipeline_run / '_pipeline.sqlite')
        try:
            state.set('existing_inventory', 'partial_audited_inventory_verified',
                      dict(manifest=binding(ROOT, manifest), summary=report))
        finally:
            state.close()
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
