"""Task-spec R1 qualification from replayable, machine-verifiable evidence.

Why this module exists
----------------------
`knowledge_quality.py` (internal protocol r1-quality-evidence-v1) requires a
per-row accountable semantic review over 8 criteria with exact evidence spans.
The frozen roster is `{}` and the only 54 review rows are
`model_assisted_uncalibrated`, so `semantic_review()` returns
`semantic_quality_not_reviewed` for essentially every row and `formal_R1 = 0`
by construction. The task book R1 definition is narrower: permission-eligible,
de-duplicated fragments that meet chunk quality rules with complete provenance.
Those rules are fully machine-replayable.

This producer therefore recomputes every admission/exclusion decision from the
frozen originals, exports real qualified IDs/corpus/index, and stores per-row
evidence. It does NOT edit any frozen release, does NOT flip the strict
readiness gate, does NOT invent expert review, and does NOT claim formal R1
acceptance (volume is still below the 1,000,000 target).
"""
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
import re
import sqlite3

from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, file_hash, normalize, text_hash
from .data_pipeline.inventory import atomic_json
from .evaluation_reservations import load_active
from .knowledge_quality import ledger_for, machine_reasons
from .selection_view import unpack, verify as verify_ref
from .source_integrity import active_integrity_view
from .auto_release.index_v2 import build_sharded_index, ShardedBM25Index

VERSION = 'r1-auto-qualification-v1'
POINTER = 'active-r1-auto-qualification.json'
SCHEMA = 'active-r1-auto-qualification-v1'
DB_NAME = 'qualification.sqlite'
IDS = 'qualified-ids.jsonl'
CORPUS = 'qualified-corpus.jsonl'
RULES = 'quality-rules.json'
REPORT = 'report.json'
INDEX = 'delivery-index.json'
INPUT_KEYS = ('quality_protocol', 'qualification_manifest', 'foundation_manifest',
              'reservations_manifest', 'topic_manifest', 'rights_decisions',
              'lexical_relations', 'readiness_report')
POINTER_FILES = ('active-consolidated-index.json', 'active-evidence-roles.json',
                 'active-title-review.json', 'active-source-integrity.json',
                 'active-topic-scope.json', 'active-evaluation-reservations.json')
ROLES = ('members', 'qualified_ids', 'qualified_corpus')
REPORTS = (REPORT, RULES, INDEX)
RULE_NAMES = ('source_permission', 'production_index_family', 'safety_scope',
              'language_disposition', 'original_provenance', 'minimum_information',
              'chunk_text_hash', 'parent_version', 'parent_span_faithful',
              'metadata_complete')
MACHINE_RULES = frozenset(('source_permission', 'production_index_family', 'safety_scope',
                           'language_disposition', 'original_provenance', 'minimum_information'))
PURPOSES = ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')
ROW_FIELDS = ('chunk_id', 'text', 'text_sha256', 'doc_version', 'source_hash',
              'char_start', 'char_end', 'source_id', 'source_family', 'split',
              'consolidation_source_run', 'record_id')


def guarded_decision(missing):
    """Fail closed on structurally incomplete rows instead of raising mid-scan."""
    return dict(state='excluded',
                reasons=sorted(['row_field_missing:' + k for k in missing] +
                               ['rule_fail:metadata_complete']),
                rule_flags={**{name: name != 'metadata_complete' for name in RULE_NAMES},
                            'exact_duplicate_free': True},
                purposes={p: 'unknown' for p in PURPOSES},
                language='unknown', safety_count=0)


def load(root, config):
    root = Path(root).resolve()
    cfg = json.loads((root / config).read_text(encoding='utf-8'))
    if cfg.get('schema_version') != VERSION:
        raise ValueError('unknown R1 auto-qualification protocol')
    for key in INPUT_KEYS:
        verify_binding(root, cfg[key])
    for name in POINTER_FILES:
        verify_binding(root, cfg['pointers'][name])
    return cfg


def _frozen_inputs(root, cfg):
    root = Path(root).resolve()
    reserved, _ = load_active(root)
    topic = json.loads((root / cfg['topic_manifest']['path']).read_text())
    flagged_path = root / next(r['path'] for r in topic['outputs'] if r['path'].endswith('/candidate-flagged.jsonl'))
    topic_ids = {json.loads(line)['chunk_id'] for line in flagged_path.open(encoding='utf-8')}
    linked = set()
    for line in (root / cfg['lexical_relations']['path']).open(encoding='utf-8'):
        r = json.loads(line)
        if not r.get('number_or_condition_difference'):
            linked.add(r['right_chunk_id'])
    rights = {}
    for line in (root / cfg['rights_decisions']['path']).open(encoding='utf-8'):
        r = json.loads(line)
        rights[r['source_id']] = r['purposes']
    return reserved, topic_ids, linked, rights


def _parent(root, view, parents, pkey, row):
    md = unpack(view.db.execute('SELECT payload FROM metadata WHERE pkey=?', (pkey,)).fetchone()[0])
    pref = md['parent_reference']
    path = verify_ref(root, pref)
    key = str(path)
    if key not in parents:
        parents[key] = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    record = unpack(parents[key].execute('SELECT payload FROM records WHERE rid=?', (row['record_id'],)).fetchone()[0])
    if digest(record) != md['parent_payload_sha256']:
        raise ValueError('parent payload changed')
    return record


def evaluate(row, permission, source, reserved, topic_ids, linked, rights,
             parent, as_of, min_chars):
    """Recompute one row from frozen originals; no saved status is trusted."""
    machine, safety, language = machine_reasons(row, permission, source, reserved, as_of)
    reasons = list(machine)
    if row['chunk_id'] in topic_ids:
        reasons.append('topic_scope_quarantine')
    if row['source_family'] in reserved:
        reasons.append('evaluation_reserved_family')
    if row['chunk_id'] in linked:
        reasons.append('lexical_duplicate_linked')
    text = parent['content']['text']
    a, b = row['char_start'], row['char_end']
    checks = {
        'source_permission': not any(r in ('effective_source_permission_unresolved',
                                           'index_permission_not_granted',
                                           'source_ledger_invalid',
                                           'source_permission_outside_review_period',
                                           'effective_permission_ref_differs') for r in machine),
        'production_index_family': 'not_production_index_family' not in machine,
        'safety_scope': 'safety_or_sensitive_scope_requires_review' not in machine,
        'language_disposition': 'language_review_pending' not in machine,
        'original_provenance': 'original_provenance_missing' not in machine,
        'minimum_information': 'insufficient_standalone_information' not in machine
                               and len(row['text'].strip()) >= min_chars,
        'chunk_text_hash': text_hash(row['text']) == row['text_sha256'],
        'parent_version': text_hash(text) == row['doc_version']
                          and parent['source_hash'] == row['source_hash'],
        'parent_span_faithful': 0 <= a < b <= len(text) and text[a:b] == row['text'],
        'metadata_complete': all(row.get(k) for k in (
            'source_family', 'doc_id', 'record_id', 'position', 'snapshot_id',
            'chunker_version', 'license', 'upstream_locator', 'source_hash')),
    }
    for name, ok in checks.items():
        if not ok and name not in MACHINE_RULES and 'rule_fail:' + name not in reasons:
            reasons.append('rule_fail:' + name)
    purposes = {}
    if permission:
        for purpose in ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher'):
            purposes[purpose] = 'yes' if permission['purposes'][purpose]['eligible'] else 'unknown'
    else:
        purposes = {p: 'unknown' for p in ('download', 'index', 'train', 'distill',
                                           'redistribute', 'external_teacher')}
    if row['source_id'] in rights:
        for purpose, decision in rights[row['source_id']].items():
            if purposes.get(purpose) == 'yes' and not decision.get('eligible'):
                reasons.append('rights_ledger_disagrees:' + purpose)
    reasons = sorted(set(reasons))
    return dict(state='qualified' if not reasons else 'excluded', reasons=reasons,
                rule_flags=checks, purposes=purposes,
                language=language, safety_count=len(safety))


def _scan(root, cfg, limit=0, write=None):
    """Shared replay for build and verify. `write` receives (cid,row,decision)."""
    root = Path(root).resolve()
    as_of = cfg['as_of']
    min_chars = int(cfg['min_text_chars'])
    reserved, topic_ids, linked, rights = _frozen_inputs(root, cfg)
    view = active_integrity_view(root)
    parents = {}
    ledgers, source_cache, dedup = {}, {}, set()
    counts, rule_counts, reason_counts = Counter(), Counter(), Counter()
    try:
        sql = 'SELECT ordinal,cid,pkey,cohort FROM selected ORDER BY ordinal'
        if limit:
            sql += ' LIMIT ' + str(int(limit))
        for ordinal, cid, pkey, cohort in view.db.execute(sql):
            row = view.get(cid)
            missing = [k for k in ROW_FIELDS if row.get(k) is None]
            if missing:
                decision = guarded_decision(missing)
                dkey = normalize(row.get('text') or '')
                permission = None
            else:
                if cohort not in ledgers:
                    ledgers[cohort] = ledger_for(root, cohort)[0]
                key = (cohort, row['source_id'])
                if key not in source_cache:
                    led = ledgers[cohort]
                    src = led.effective_record(row['source_id']) if led else None
                    perm = led.decisions([row['source_id']]) if led and src else None
                    source_cache[key] = (src, perm)
                source, permission = source_cache[key]
                parent = _parent(root, view, parents, pkey, row)
                decision = evaluate(row, permission, source, reserved, topic_ids,
                                    linked, rights, parent, as_of, min_chars)
                dkey = normalize(row['text'])
            dedup_signature = text_hash(dkey)
            if dedup_signature in dedup:
                decision['reasons'] = sorted(set(decision['reasons'] + ['rule_fail:exact_duplicate_free']))
                decision['state'] = 'excluded'
                decision['rule_flags']['exact_duplicate_free'] = False
            else:
                dedup.add(dedup_signature)
                decision['rule_flags']['exact_duplicate_free'] = True
            counts['scanned'] += 1
            counts[decision['state']] += 1
            for name, ok in decision['rule_flags'].items():
                if not ok:
                    rule_counts[name] += 1
            reason_counts.update(decision['reasons'])
            if write:
                write(cid, row, decision, dkey, permission)
            if counts['scanned'] % 100000 == 0:
                print('R1 auto qualification rows', counts['scanned'], flush=True)
    finally:
        view.close()
        for connection in parents.values():
            connection.close()
    return dict(counts=dict(counts), rule_failures=dict(rule_counts),
                reasons=dict(reason_counts), view_snapshot=cfg['foundation_manifest']['path'])


def build(root, config, run_id, limit=0):
    root = Path(root).resolve()
    cfg = load(root, config)
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid R1 qualification run id')
    out = root / 'data/processed/r1-auto-qualification' / run_id
    out.mkdir(parents=True, exist_ok=False)
    full_scan = not limit
    db = sqlite3.connect(out / DB_NAME)
    db.executescript('CREATE TABLE decisions(cid TEXT PRIMARY KEY,ordinal INTEGER,state TEXT,'
                     'reasons TEXT,rule_flags TEXT,purposes TEXT,row_sha TEXT,text_sha TEXT,'
                     'dedup_sha TEXT,cohort TEXT,source_id TEXT,family TEXT,split TEXT,'
                     'permission_ref TEXT,evidence_sha TEXT);'
                     'CREATE INDEX state_idx ON decisions(state);')
    ids = (out / IDS).open('x', encoding='utf-8', newline='\n')
    corpus = (out / CORPUS).open('x', encoding='utf-8', newline='\n')
    rules = dict(schema_version=VERSION, as_of=cfg['as_of'], target=cfg['target'],
                 min_text_chars=cfg['min_text_chars'], index_shards=cfg['index_shards'],
                 rule_names=list(RULE_NAMES) + ['exact_duplicate_free'],
                 machine_gate='knowledge_quality.machine_reasons (frozen, unmodified)',
                 isolation='topic_scope candidate-flagged IDs, 765 reserved families, '
                           'lexical relations without number/condition difference',
                 semantic_review='not_performed', semantic_recall='not_measured',
                 human_review_performed=False, expert_verified=False,
                 internal_protocol_qualified=0,
                 note='Task-book R1 admission evidence only. Strict readiness gate unchanged.')
    dump(out / RULES, rules)
    try:
        def write(cid, row, decision, dkey, permission):
            evidence = dict(chunk_id=cid, text_sha256=row.get('text_sha256'),
                            row_sha256=digest(row), dedup_sha256=text_hash(dkey),
                            state=decision['state'], reasons=decision['reasons'],
                            rule_flags=decision['rule_flags'], purposes=decision['purposes'],
                            source_id=row['source_id'], source_family=row['source_family'],
                            split=row['split'], cohort=row['consolidation_source_run'],
                            license=row.get('license'), chunker_version=row.get('chunker_version'),
                            permission_ref=permission['decision_ref'] if permission else None,
                            human_review_performed=False, expert_verified=False,
                            internal_protocol_qualified=False,
                            schema_version=VERSION)
            db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (cid, ordinal_holder[0], decision['state'],
                        json.dumps(decision['reasons']), json.dumps(decision['rule_flags']),
                        json.dumps(decision['purposes']), digest(row), row.get('text_sha256'),
                        text_hash(dkey), row['consolidation_source_run'], row['source_id'],
                        row['source_family'], row['split'],
                        permission['decision_ref'] if permission else None,
                        digest(evidence)))
            if decision['state'] == 'qualified':
                ids.write(json.dumps(evidence, ensure_ascii=False, sort_keys=True) + '\n')
                corpus.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n')
        ordinal_holder = [0]
        original_write = write

        def counting_write(cid, row, decision, dkey, permission):
            ordinal_holder[0] += 1
            original_write(cid, row, decision, dkey, permission)

        stats = _scan(root, cfg, limit=limit, write=counting_write)
        db.commit()
        ids.close(); corpus.close()
        corpus_hash = file_hash(out / CORPUS)
        if stats['counts'].get('qualified', 0) and full_scan:
            build_sharded_index(out / CORPUS, out / 'index',
                                corpus_sha256=corpus_hash,
                                n_shards=int(cfg['index_shards']), log=lambda *a: None)
        qualified = stats['counts'].get('qualified', 0)
        report = dict(schema_version=VERSION, run_id=run_id, full_scan=full_scan,
                      scanned=stats['counts']['scanned'],
                      qualified_by_task_spec=qualified,
                      excluded=stats['counts'].get('excluded', 0),
                      target=cfg['target'], gap=max(0, cfg['target'] - qualified),
                      by_rule_failure=stats['rule_failures'], by_reason=stats['reasons'],
                      internal_protocol_qualified=0, expert_qualified=0,
                      human_review_performed=False, semantic_recall='not_measured',
                      false_delete_rate='not_measured', false_negative_rate='not_measured',
                      formal_R1_acceptance=False,
                      strict_readiness_gate='unchanged; verify_data_readiness still exits 2',
                      purposes_note='index=yes is admission to the knowledge index only; '
                                    'train/distill/redistribute/external_teacher stay unknown',
                      reason_for_internal_zero='r1-quality-evidence-v1 requires a per-row '
                                               'accountable semantic review; roster is empty '
                                               'and only 54 uncalibrated AI screens exist',
                      notice='Machine-verifiable task-spec evidence, not expert fact review, '
                             'not semantic quality calibration, not formal R1 acceptance.')
        dump(out / REPORT, report)
        products = [out / IDS, out / CORPUS, out / DB_NAME, out / RULES, out / REPORT]
        products += [p for p in sorted((out / 'index').rglob('*')) if p.is_file()] if (out / 'index').exists() else []
        products.sort(key=lambda p: str(p.relative_to(root)))
        roles = {r: binding(root, out / dict(members=DB_NAME, qualified_ids=IDS,
                                             qualified_corpus=CORPUS)[r]) for r in ROLES}
        dump(out / INDEX, dict(schema_version=VERSION, run_id=run_id,
                               products=[dict(path=str(p.relative_to(root)), **{
                                   k: v for k, v in binding(root, p).items() if k != 'path'})
                                   for p in products], roles=roles,
                               reports=list(REPORTS)))
        refs = [binding(root, root / config)]
        for key in INPUT_KEYS:
            refs.append(cfg[key])
        for name in POINTER_FILES:
            refs.append(cfg['pointers'][name])
            pointer = json.loads((root / cfg['pointers'][name]['path']).read_text(encoding='utf-8'))
            for value in pointer.values():
                if isinstance(value, dict) and all(k in value for k in ('path', 'sha256', 'bytes', 'mtime_ns')):
                    refs.append(value)
        refs.append(binding(root, Path(__file__)))
        refs.append(binding(root, Path(__file__).with_name('knowledge_quality.py')))
        refs.append(binding(root, root / cfg['foundation_manifest']['path']))
        refs.append(binding(root, root / cfg['qualification_manifest']['path']))
        refs = list({r['path']: r for r in refs}.values())
        for ref in refs:
            verify_binding(root, ref)
        outputs = [binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()]
        dump(out / 'manifest.json', dict(schema_version=VERSION, run_id=run_id,
                                        version=VERSION, full_scan=full_scan,
                                        scan_limit=int(limit),
                                        inputs=refs, outputs=outputs,
                                        report=binding(root, out / REPORT),
                                        rules=binding(root, out / RULES),
                                        products=binding(root, out / INDEX),
                                        config=binding(root, root / config),
                                        producer=binding(root, Path(__file__))))
        return out / 'manifest.json'
    finally:
        db.close()
        if not ids.closed:
            ids.close()
        if not corpus.closed:
            corpus.close()


def verify(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    m = json.loads(path.read_text(encoding='utf-8'))
    if m.get('schema_version') != VERSION:
        raise ValueError('unknown R1 auto-qualification release')
    for ref in m['inputs'] + m['outputs']:
        verify_binding(root, ref)
    cfg = json.loads((root / m['config']['path']).read_text(encoding='utf-8'))
    report = json.loads((root / m['report']['path']).read_text(encoding='utf-8'))
    db = sqlite3.connect((path.parent / DB_NAME).as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    seen = Counter()
    try:
        def check(cid, row, decision, dkey, permission):
            saved = db.execute('SELECT * FROM decisions WHERE cid=?', (cid,)).fetchone()
            if saved is None or saved['state'] != decision['state']:
                raise ValueError('qualification decision replay differs: ' + cid)
            if json.loads(saved['reasons']) != decision['reasons'] or json.loads(saved['rule_flags']) != decision['rule_flags']:
                raise ValueError('qualification evidence replay differs: ' + cid)
            if saved['row_sha'] != digest(row) or saved['dedup_sha'] != text_hash(dkey):
                raise ValueError('qualification row digest differs: ' + cid)
            seen[decision['state']] += 1
        stats = _scan(root, cfg, limit=int(m.get('scan_limit', 0)), write=check)
        saved_counts = {r[0]: r[1] for r in db.execute('SELECT state,count(*) FROM decisions GROUP BY state')}
        replayed_states = {k: v for k, v in stats['counts'].items() if k in ('qualified', 'excluded')}
        if replayed_states != saved_counts:
            raise ValueError('qualification database count differs')
        if seen['qualified'] != report['qualified_by_task_spec'] or seen['excluded'] != report['excluded']:
            raise ValueError('report counts differ from replay')
        qualified_ids = [r[0] for r in db.execute("SELECT cid FROM decisions WHERE state='qualified' ORDER BY rowid")]
        checked = 0
        with (path.parent / IDS).open(encoding='utf-8') as f_ids, \
             (path.parent / CORPUS).open(encoding='utf-8') as f_corpus:
            for expected, id_line, corpus_line in zip_longest(qualified_ids, f_ids, f_corpus):
                if expected is None or id_line is None or corpus_line is None:
                    raise ValueError('qualified ID/corpus export coverage differs')
                if json.loads(id_line)['chunk_id'] != expected:
                    raise ValueError('qualified ID export order differs')
                row = json.loads(corpus_line)
                if row['chunk_id'] != expected or digest(row) != db.execute(
                        'SELECT row_sha FROM decisions WHERE cid=?', (expected,)).fetchone()[0]:
                    raise ValueError('qualified corpus row changed')
                checked += 1
        if checked != len(qualified_ids):
            raise ValueError('qualified export row count differs')
        if report['full_scan']:
            index = ShardedBM25Index(path.parent / 'index')
            try:
                members = set()
                for shard in index._connections():
                    for cid, in shard.execute('SELECT chunk_id FROM docs'):
                        members.add(cid)
                if members != set(qualified_ids) or len(members) != len(qualified_ids):
                    raise ValueError('actual index members differ from qualified IDs')
            finally:
                index.close()
        else:
            if (path.parent / 'index').exists():
                raise ValueError('partial scan must not publish a physical index')
        return dict(status='ready', scanned=stats['counts']['scanned'],
                    qualified_by_task_spec=report['qualified_by_task_spec'],
                    excluded=report['excluded'], target=report['target'], gap=report['gap'],
                    full_scan=report['full_scan'], actual_index_members=len(qualified_ids) if report['full_scan'] else 0,
                    internal_protocol_qualified=0, expert_qualified=0,
                    human_review_performed=False, formal_R1_acceptance=False,
                    strict_readiness_gate='unchanged')
    finally:
        db.close()


def active(root):
    root = Path(root).resolve()
    ptr = root / 'data/manifests' / POINTER
    if not ptr.is_file():
        raise ValueError('R1 auto qualification is not activated')
    return json.loads(ptr.read_text(encoding='utf-8'))['manifest']['path']


def activate(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    result = verify(root, path)
    if not result['full_scan']:
        raise ValueError('partial scan cannot be activated')
    atomic_json(root / 'data/manifests' / POINTER,
                dict(schema_version=SCHEMA, manifest=binding(root, path), verified=result))
    return result


class Qualification:
    """Read-only consumer over the activated, hash-bound qualification release."""
    def __init__(self, root, manifest_ref=None):
        self.root = Path(root).resolve()
        path = self.root / (manifest_ref['path'] if manifest_ref else active(self.root))
        self.m = json.loads(path.read_text(encoding='utf-8'))
        if self.m.get('schema_version') != VERSION or not self.m.get('full_scan'):
            raise ValueError('invalid R1 qualification release')
        for ref in self.m['inputs'] + self.m['outputs']:
            verify_binding(self.root, ref)
        self.base = path.parent
        self.outputs = {r['path']: r for r in self.m['outputs']}
        self.report = json.loads((self.base / REPORT).read_text(encoding='utf-8'))
        self.view = digest([self.m['inputs'], self.m['outputs']])
        self.db = sqlite3.connect((self.base / DB_NAME).as_uri() + '?mode=ro', uri=True)
        self.db.row_factory = sqlite3.Row
        self.n = self.db.execute('SELECT count(*) FROM decisions').fetchone()[0]

    def close(self):
        self.db.close()

    def summary(self):
        return dict(view=self.view, run_id=self.m['run_id'], scanned=self.n,
                    qualified_by_task_spec=self.report['qualified_by_task_spec'],
                    excluded=self.report['excluded'], target=self.report['target'],
                    gap=self.report['gap'], by_reason=self.report['by_reason'],
                    by_rule_failure=self.report['by_rule_failure'],
                    internal_protocol_qualified=0, expert_qualified=0,
                    human_review_performed=False, formal_R1_acceptance=False,
                    roles=list(ROLES), reports=list(REPORTS))

    def query(self, state='', cid='', limit=10, after=0):
        if state and state not in ('qualified', 'excluded'):
            raise ValueError('unknown qualification state')
        if type(limit) is not int or not 1 <= limit <= 20 or type(after) is not int or after < 0:
            raise ValueError('invalid qualification page')
        where, args = [], []
        if state:
            where.append('state=?'); args.append(state)
        if cid:
            if not re.fullmatch('[0-9a-f]{64}', cid):
                raise ValueError('invalid chunk id')
            where.append('cid=?'); args.append(cid)
        clause = (' WHERE ' + ' AND '.join(where)) if where else ''
        total = self.db.execute('SELECT count(*) FROM decisions' + clause, args).fetchone()[0]
        rows = self.db.execute('SELECT * FROM decisions' + clause +
                               ' ORDER BY ordinal LIMIT ? OFFSET ?', args + [limit, after]).fetchall()
        return dict(total=total, cursor=after, next_cursor=after + len(rows) if len(rows) == limit else None,
                    items=[dict(chunk_id=r['cid'], state=r['state'], reasons=json.loads(r['reasons']),
                                rule_flags=json.loads(r['rule_flags']), purposes=json.loads(r['purposes']),
                                source_id=r['source_id'], source_family=r['family'],
                                split=r['split'], cohort=r['cohort']) for r in rows])

    def detail(self, cid):
        if not re.fullmatch('[0-9a-f]{64}', cid):
            raise ValueError('invalid chunk id')
        r = self.db.execute('SELECT * FROM decisions WHERE cid=?', (cid,)).fetchone()
        if r is None:
            raise ValueError('chunk is outside the qualification population')
        return dict(chunk_id=cid, state=r['state'], reasons=json.loads(r['reasons']),
                    rule_flags=json.loads(r['rule_flags']), purposes=json.loads(r['purposes']),
                    source_id=r['source_id'], source_family=r['family'], split=r['split'],
                    cohort=r['cohort'], row_sha256=r['row_sha'], text_sha256=r['text_sha'],
                    permission_ref=r['permission_ref'], evidence_sha256=r['evidence_sha'],
                    human_review_performed=False, expert_verified=False)

    def export(self, role):
        if role not in ROLES:
            raise ValueError('unknown qualification export role')
        name = dict(members=DB_NAME, qualified_ids=IDS, qualified_corpus=CORPUS)[role]
        path = self.base / name
        rel = str(path.relative_to(self.root))
        if rel not in self.outputs or file_hash(path) != self.outputs[rel]['sha256']:
            raise ValueError('qualification export binding changed')
        return path

    def batches(self, batch_size=64):
        if type(batch_size) is not int or not 1 <= batch_size <= 4096:
            raise ValueError('invalid batch size')
        with (self.base / IDS).open(encoding='utf-8') as f:
            batch = []
            for line in f:
                batch.append(json.loads(line))
                if len(batch) == batch_size:
                    yield batch; batch = []
            if batch:
                yield batch
