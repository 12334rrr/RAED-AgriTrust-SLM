"""Complete, uniformly formatted expert-review package over the frozen corpus.

Purpose
-------
The user has no domain experts in this session. This producer therefore builds
a *deliverable for external review*: every real, de-duplicated fragment in the
frozen selection view is emitted once, in one stable schema, with complete
provenance, machine-side screening evidence, and an explicitly empty expert
review block. Nothing here grants qualification. `formal_R1_acceptance`,
`human_review_performed` and `expert_verified` stay false, the strict readiness
gate is untouched, the teacher gate is untouched, and no data leaves the host.

The 1,011,524 members are read from `selection.sqlite` by byte offset from the
frozen original corpora. Internal three-layer screens (role / title / topic /
integrity) previously reduced the serving population to 802,956; a review
package must NOT inherit that reduction, because deciding those excluded rows
is precisely the expert's job. Their status is recorded as evidence, not
silently dropped, and never counted as qualified.
"""
from collections import Counter
import csv
from functools import lru_cache
import json
from pathlib import Path
import re
import sqlite3

from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, file_hash, normalize, text_hash
from .data_pipeline.inventory import atomic_json
from .selection_view import View, unpack, verify as verify_ref
from .auto_release.index_v2 import build_sharded_index, ShardedBM25Index

VERSION = 'expert-review-package-v1'
POINTER = 'active-expert-review-package.json'
SCHEMA = 'active-expert-review-package-v1'
ITEMS = 'review-items.jsonl'
DB_NAME = 'review-items.sqlite'
PROTOCOL = 'review-protocol.json'
DECISION_SCHEMA = 'review-decisions.schema.json'
SHEET = 'review-sheet-template.csv'
RULES = 'quality-rules.json'
REPORT = 'report.json'
INDEX = 'delivery-index.json'

SELECTION_POINTER = 'data/manifests/active-consolidated-index.json'
ROLES = ('review_items', 'review_items_db', 'review_protocol', 'review_sheet')
REPORTS = (REPORT, RULES, PROTOCOL, DECISION_SCHEMA, INDEX)
PURPOSES = ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')
CRITERIA = ('agricultural_relevance', 'independent_comprehension', 'faithful_source',
            'conditions_and_roles', 'timeliness', 'information_density',
            'safety_applicability', 'semantic_duplicates')
DOSE_FIELDS = ('formulation', 'concentration', 'crop', 'target', 'dose_unit',
               'usage', 'pre_harvest_interval', 'region', 'date')

INPUT_KEYS = ('quality_protocol', 'foundation_manifest', 'r1_manifest',
              'consolidated_pointer', 'selection_consumption', 'selection_database',
              'foundation_database', 'r1_database')
POINTER_FILES = ('active-consolidated-index.json', 'active-data-foundation.json',
                 'active-r1-auto-qualification.json')

REVIEW_DECISION_VALUES = ('accept', 'revise', 'quarantine', 'unanswerable')
CRITERION_DECISION_VALUES = ('pass', 'fail', 'needs_clarification', 'not_applicable')


def blank_criterion():
    return dict(decision=None, basis=None, evidence_spans=[])


def template_item():
    """The exact key set every emitted row must have. Types are fixed too."""
    return dict(
        schema_version=VERSION,
        review_item_id='',
        ordinal=0,
        item_sha256='',
        review_status='pending_expert_review',
        # --- original text ---
        text='', text_sha256='', text_char_length=0,
        char_start=0, char_end=0, oversize=False,
        title_path=[], position={}, chunker_version='',
        content_completeness='', evidence_level='',
        # --- provenance / rights ---
        chunk_id='', record_id='', doc_id='', doc_version='',
        source_id='', source_family='', source_hash='',
        upstream_locator={}, snapshot_id='', split='', split_group_id='',
        cohort='', license='', license_scope='',
        rights_decision_ref='', quality_decision_ref='',
        source_attribution={}, boundary_repair={},
        # --- agricultural context (never invented) ---
        agricultural_context={
            'language': None,
            'crop': None, 'region': None, 'growth_stage': None,
            'validity': None, 'applicable_conditions': None,
            'field_states': {},
            'note': ('Frozen parent metadata does not record these five fields. '
                     'They are deliberately null and must be supplied by a real '
                     'reviewer; no extraction or agronomic inference was performed.'),
        },
        # --- replayable machine-side evidence ---
        machine_screening={
            'in_full_inventory': False,
            'foundation_terminal_state': None,
            'foundation_reasons': [],
            'purposes': {p: 'unknown' for p in PURPOSES},
            'r1_task_spec_state': 'outside_qualification_scope',
            'r1_rule_flags': None,
            'r1_reasons': [],
            'internal_protocol_qualified': False,
            'prior_screen_note': '',
        },
        provenance_verification={
            'selection_row_sha': '',
            'original_row_sha256': '',
            'text_hash_matches': False,
            'span_length_matches': False,
            'span_within_parent': False,
            'parent_span_faithful': False,
            'parent_chars': 0,
            'parent_reference': {},
            'parent_payload_sha256': '',
            'verification_scope': ('Frozen byte-addressed original row, text SHA-256, '
                                   'character span and parent full text were replayed; '
                                   'no source text was rewritten.'),
        },
        # --- the expert fills exactly this block ---
        expert_review={
            'reviewer_id': None,
            'reviewer_role': None,
            'reviewer_authorization_evidence': None,
            'reviewed_at': None,
            'decision': None,
            'criteria': {name: blank_criterion() for name in CRITERIA},
            'agricultural_fact_accuracy': None,
            'pesticide_case': None,
            'dose_fields': {name: None for name in DOSE_FIELDS},
            'hallucination_dimension': None,
            'language_verified': None,
            'crop_verified': None,
            'region_verified': None,
            'growth_stage_verified': None,
            'applicable_conditions_verified': None,
            'evidence_quote': None,
            'evidence_spans': [],
            'notes': None,
            'reviewer_signature': None,
        },
        status_flags={
            'human_review_performed': False,
            'expert_verified': False,
            'formal_R1_qualified': False,
            'formal_R1_acceptance': False,
            'teacher_distillation': False,
            'external_data_egress': False,
            'strict_readiness_gate': 'unchanged; verify_data_readiness still exits 2',
            'package_purpose': ('Local-only review artifact for a real agricultural '
                                'expert. Not a qualification, not a training release, '
                                'not an evaluation result.'),
        },
    )


EXPECTED_KEYS = frozenset(template_item())
MACHINE_PART_KEYS = frozenset(k for k in EXPECTED_KEYS
                              if k not in ('item_sha256', 'expert_review'))


def machine_part(item):
    return {k: item[k] for k in sorted(MACHINE_PART_KEYS)}


def item_signature(item):
    return digest(machine_part(item))


def _stat_verify(root, ref):
    """O(1) runtime guard for multi-GB frozen artifacts; full SHA on verify()."""
    st = (root / ref['path']).stat()
    if (st.st_size, st.st_mtime_ns) != (ref['bytes'], ref['mtime_ns']):
        raise ValueError('frozen evidence changed: ' + ref['path'])


def load(root, config):
    root = Path(root).resolve()
    cfg = json.loads((root / config).read_text(encoding='utf-8'))
    if cfg.get('schema_version') != VERSION:
        raise ValueError('unknown expert review package protocol')
    for key in INPUT_KEYS:
        verify_binding(root, cfg[key])
    for name in POINTER_FILES:
        verify_binding(root, cfg['pointers'][name])
    protocol = json.loads((root / cfg['quality_protocol']['path']).read_text(encoding='utf-8'))
    if protocol.get('criteria') != list(CRITERIA):
        raise ValueError('frozen 8-criterion protocol changed')
    return cfg


def _selection(root, cfg):
    ptr = json.loads((root / cfg['consolidated_pointer']['path']).read_text(encoding='utf-8'))
    consumption = json.loads(verify_ref(
        root, dict(path=ptr['consumption_path'], sha256=ptr['consumption_sha256'])
    ).read_text(encoding='utf-8'))
    if consumption.get('schema_version') != 'frozen-selection-index-view-v1' \
            or consumption.get('status') != 'ready':
        raise ValueError('frozen selection view is not ready')
    if consumption['index_eligible_chunks'] != int(cfg['expected_members']):
        raise ValueError('frozen selection member count changed')
    view = View(root, consumption,
                root / 'data/processed/acquisition-release' / ptr['run_id'])
    return view, consumption


@lru_cache(maxsize=8192)
def _parent_text(root_str, pkey, parent_path, record_id, expected_sha):
    root = Path(root_str)
    path = verify_ref(root, json.loads(parent_path))
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    try:
        found = db.execute('SELECT payload FROM records WHERE rid=?', (record_id,)).fetchone()
        if found is None:
            raise ValueError('selected parent record missing')
        record = unpack(found[0])
    finally:
        db.close()
    if digest(record) != expected_sha:
        raise ValueError('parent payload changed')
    return record['content']['text']


def _scan(root, cfg, limit=0, write=None):
    """Replay every frozen selected row. `write` receives (ordinal, cid, item)."""
    root = Path(root).resolve()
    view, consumption = _selection(root, cfg)
    fdb = sqlite3.connect((root / cfg['foundation_database']['path']).as_uri()
                          + '?mode=ro', uri=True)
    rdb = sqlite3.connect((root / cfg['r1_database']['path']).as_uri()
                          + '?mode=ro', uri=True)
    counts = Counter()
    cohort_counts = Counter()
    license_counts = Counter()
    language_counts = Counter()
    exact_text = set()
    try:
        sql = ('SELECT ordinal,cid,pkey,cohort,row_sha FROM selected ORDER BY ordinal')
        if limit:
            sql += ' LIMIT ' + str(int(limit))
        for ordinal, cid, pkey, cohort, row_sha in view.db.execute(sql):
            row = view.get(cid)
            prov = row.get('context_metadata_provenance') or {}
            pref = prov.get('parent_reference')
            parent = None
            if pref:
                parent = _parent_text(
                    str(root), pkey,
                    json.dumps(pref, sort_keys=True),
                    prov['parent_record_id'], prov['parent_payload_sha256'])
            item = template_item()
            text = row['text']
            a, b = int(row['char_start']), int(row['char_end'])
            fd = fdb.execute(
                'SELECT terminal_state,reasons,purposes FROM members WHERE cid=?',
                (cid,)).fetchone()
            rq = rdb.execute(
                'SELECT state,reasons,rule_flags,purposes FROM decisions WHERE cid=?',
                (cid,)).fetchone()
            purposes = (json.loads(fd[2]) if fd else
                        {p: 'unknown' for p in PURPOSES})
            item.update(dict(
                review_item_id=digest([VERSION, cid, row.get('text_sha256')]),
                ordinal=int(ordinal),
                text=text,
                text_sha256=row.get('text_sha256'),
                text_char_length=len(text),
                char_start=a, char_end=b,
                oversize=bool(row.get('oversize', False)),
                title_path=row.get('title_path') or [],
                position=row.get('position') or {},
                chunker_version=row.get('chunker_version') or '',
                content_completeness=row.get('content_completeness') or '',
                evidence_level=row.get('evidence_level') or '',
                chunk_id=cid,
                record_id=row.get('record_id'), doc_id=row.get('doc_id'),
                doc_version=row.get('doc_version'),
                source_id=row.get('source_id'), source_family=row.get('source_family'),
                source_hash=row.get('source_hash'),
                upstream_locator=row.get('upstream_locator') or {},
                snapshot_id=row.get('snapshot_id'), split=row.get('split'),
                split_group_id=row.get('split_group_id'), cohort=cohort,
                license=row.get('license'), license_scope=row.get('license_scope'),
                rights_decision_ref=row.get('rights_decision_ref'),
                quality_decision_ref=row.get('quality_decision_ref'),
                source_attribution=row.get('source_attribution') or {},
                boundary_repair=row.get('boundary_repair') or {},
            ))
            item['agricultural_context'].update(dict(
                language=row.get('language'),
                crop=row.get('crop'), region=row.get('region'),
                growth_stage=row.get('growth_stage'), validity=row.get('validity'),
                applicable_conditions=row.get('applicable_conditions'),
                field_states=prov.get('field_states') or {},
            ))
            screen = item['machine_screening']
            if fd:
                screen.update(dict(
                    in_full_inventory=True,
                    foundation_terminal_state=fd[0],
                    foundation_reasons=json.loads(fd[1]),
                    purposes=purposes,
                    r1_task_spec_state=rq[0] if rq else 'not_evaluated',
                    r1_rule_flags=json.loads(rq[2]) if rq else None,
                    r1_reasons=json.loads(rq[1]) if rq else [],
                    prior_screen_note=('Present in the 802,956-row frozen qualification '
                                       'population; decisions are machine-side only.'),
                ))
            else:
                screen.update(dict(
                    in_full_inventory=False,
                    prior_screen_note=('Excluded by the frozen internal three-layer '
                                       'screen (source role / title / topic / integrity) '
                                       'before the 802,956-row qualification population. '
                                       'Included here so a real expert can decide it; '
                                       'NOT qualified and NOT counted as R1.'),
                ))
            faithful = parent is not None and 0 <= a < b <= len(parent) \
                and parent[a:b] == text
            item['provenance_verification'].update(dict(
                selection_row_sha=row_sha,
                original_row_sha256=digest(row),
                text_hash_matches=text_hash(text) == row.get('text_sha256'),
                span_length_matches=(b - a) == len(text) and b > a and a >= 0,
                span_within_parent=parent is not None and 0 <= a < b <= len(parent),
                parent_span_faithful=bool(faithful),
                parent_chars=len(parent) if parent is not None else 0,
                parent_reference=pref or {},
                parent_payload_sha256=prov.get('parent_payload_sha256') or '',
            ))
            if not (item['provenance_verification']['text_hash_matches']
                    and item['provenance_verification']['span_length_matches']
                    and faithful):
                raise ValueError('frozen provenance replay failed: ' + cid)
            if set(item) != EXPECTED_KEYS:
                raise ValueError('item key set changed: ' + cid)
            item['item_sha256'] = item_signature(item)
            counts['scanned'] += 1
            counts['in_full_inventory' if fd else 'outside_qualification_population'] += 1
            counts['r1_' + (rq[0] if rq else 'not_evaluated')] += 1
            cohort_counts[cohort] += 1
            license_counts[str(row.get('license'))] += 1
            language_counts[str(row.get('language'))] += 1
            exact_text.add(text_hash(normalize(text)))
            if write:
                write(int(ordinal), cid, item)
            if counts['scanned'] % 100000 == 0:
                print('expert review package rows', counts['scanned'], flush=True)
    finally:
        view.close()
        fdb.close()
        rdb.close()
    return dict(counts=dict(counts), cohorts=dict(cohort_counts),
                licenses=dict(license_counts), languages=dict(language_counts),
                exact_duplicate_rows=counts['scanned'] - len(exact_text),
                distinct_normalized_texts=len(exact_text),
                expected_members=consumption['index_eligible_chunks'],
                selection_sha256=consumption['selection_sha256'],
                corpus_sha256=consumption['corpus_sha256'])


def _protocol(root, cfg, members):
    p = json.loads((root / cfg['quality_protocol']['path']).read_text(encoding='utf-8'))
    return dict(
        schema_version=VERSION + '-protocol',
        package_items=members,
        review_goal=('A real agricultural expert decides, per fragment, whether it is '
                     'agriculturally relevant, independently comprehensible, faithful '
                     'to its source, condition-complete, timely, information-dense, '
                     'safe/applicable and free of semantic duplication.'),
        criteria=[dict(name=n, decision_values=list(CRITERION_DECISION_VALUES),
                       required_fields=['decision', 'basis', 'evidence_spans'],
                       evidence_span_rule='Character offsets into `text`, with the exact '
                                          'verbatim surface; never paraphrase.')
                  for n in CRITERIA],
        decision_values=list(REVIEW_DECISION_VALUES),
        dose_fields=list(DOSE_FIELDS),
        reviewer_requirements=dict(
            role='domain_expert',
            independent_identity_ref='required',
            authorization_evidence='required',
            synthetic=False,
            roster_note=('The frozen roster is currently empty. No reviewer identity is '
                         'invented here; supply a real, independently verifiable roster '
                         'before importing decisions.'),
        ),
        frozen_protocol=dict(schema_version=p['schema_version'], criteria=p['criteria'],
                             null_policy=p['null_policy'],
                             safety_policy=p['safety_policy'],
                             formal_count_policy=p['formal_count_policy']),
        critical_rules=[
            'Do not edit any field outside `expert_review`; `item_sha256` binds them.',
            'Null agricultural fields are legitimate missing values, not zero or "none".',
            'Never infer pesticide dose, unit, crop, target or pre-harvest interval.',
            'A mention is not an applicability assertion.',
            'Unresolved safety/chemical/clinical signals must be quarantined, not guessed.',
            'Review decisions do not by themselves grant formal R1 acceptance.',
        ],
        import_contract='review-decisions.schema.json',
        human_review_performed=False,
        expert_verified=False,
        formal_R1_acceptance=False,
    )


def _decision_schema():
    criterion = dict(type='object', required=['decision', 'basis', 'evidence_spans'],
                     properties=dict(decision=dict(enum=list(CRITERION_DECISION_VALUES)),
                                     basis=dict(type='string', minLength=1),
                                     evidence_spans=dict(type='array', items=dict(
                                         type='object', required=['start', 'end', 'surface'],
                                         properties=dict(start=dict(type='integer'),
                                                         end=dict(type='integer'),
                                                         surface=dict(type='string'))))))
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'title': 'expert-review-decision-v1',
        'type': 'object',
        'required': ['review_item_id', 'item_sha256', 'chunk_id', 'reviewer_id',
                     'reviewer_role', 'reviewer_authorization_evidence', 'reviewed_at',
                     'decision', 'criteria'],
        'properties': dict(
            review_item_id=dict(type='string', pattern='^[0-9a-f]{64}$'),
            item_sha256=dict(type='string', pattern='^[0-9a-f]{64}$'),
            chunk_id=dict(type='string', pattern='^[0-9a-f]{64}$'),
            reviewer_id=dict(type='string', minLength=1),
            reviewer_role=dict(const='domain_expert'),
            reviewer_authorization_evidence=dict(type='string', minLength=1),
            reviewed_at=dict(type='string', format='date-time'),
            decision=dict(enum=list(REVIEW_DECISION_VALUES)),
            criteria=dict(type='object', required=list(CRITERIA),
                          properties={n: criterion for n in CRITERIA}),
            agricultural_fact_accuracy=dict(type=['string', 'null']),
            pesticide_case=dict(type=['boolean', 'null']),
            dose_fields=dict(type='object', properties={n: dict(type=['string', 'null'])
                                                        for n in DOSE_FIELDS}),
            hallucination_dimension=dict(type=['string', 'null']),
            language_verified=dict(type=['string', 'null']),
            crop_verified=dict(type=['string', 'null']),
            region_verified=dict(type=['string', 'null']),
            growth_stage_verified=dict(type=['string', 'null']),
            applicable_conditions_verified=dict(type=['string', 'null']),
            evidence_quote=dict(type=['string', 'null']),
            evidence_spans=dict(type='array'),
            notes=dict(type=['string', 'null']),
            reviewer_signature=dict(type=['string', 'null']),
        ),
    }


SHEET_COLUMNS = (
    'review_item_id', 'item_sha256', 'chunk_id', 'reviewer_id', 'reviewer_role',
    'reviewer_authorization_evidence', 'reviewed_at', 'decision',
    *[f'criterion_{n}_decision' for n in CRITERIA],
    *[f'criterion_{n}_basis' for n in CRITERIA],
    'evidence_quote', 'evidence_spans', 'agricultural_fact_accuracy',
    'pesticide_case', *[f'dose_{n}' for n in DOSE_FIELDS],
    'hallucination_dimension', 'language_verified', 'crop_verified',
    'region_verified', 'growth_stage_verified',
    'applicable_conditions_verified', 'notes', 'reviewer_signature',
)


def _sheet(path):
    with path.open('w', encoding='utf-8', newline='') as fh:
        writer = csv.writer(fh, lineterminator='\n')
        writer.writerow(SHEET_COLUMNS)
        writer.writerow(['TEMPLATE_ONLY_NOT_A_REVIEW'] * len(SHEET_COLUMNS))


def build(root, config, run_id, limit=0):
    root = Path(root).resolve()
    cfg = load(root, config)
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid expert review package run id')
    out = root / 'data/processed/expert-review-package' / run_id
    out.mkdir(parents=True, exist_ok=False)
    full_scan = not limit
    db = sqlite3.connect(out / DB_NAME)
    db.executescript(
        'CREATE TABLE items(ordinal INTEGER PRIMARY KEY,review_item_id TEXT UNIQUE,'
        'chunk_id TEXT UNIQUE,text_sha256 TEXT,item_sha256 TEXT,language TEXT,'
        'cohort TEXT,source_id TEXT,source_family TEXT,split TEXT,license TEXT,'
        'text_chars INTEGER,in_full_inventory INTEGER,foundation_state TEXT,'
        'r1_state TEXT,byte_offset INTEGER,byte_length INTEGER);'
        'CREATE INDEX cohort_idx ON items(cohort);'
        'CREATE INDEX r1_idx ON items(r1_state);')
    items = (out / ITEMS).open('xb')
    try:
        def write(ordinal, cid, item):
            line = (json.dumps(item, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')
            offset = items.tell()
            items.write(line)
            screen = item['machine_screening']
            db.execute('INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (ordinal, item['review_item_id'], cid, item['text_sha256'],
                        item['item_sha256'], item['agricultural_context']['language'],
                        item['cohort'], item['source_id'], item['source_family'],
                        item['split'], item['license'], item['text_char_length'],
                        int(screen['in_full_inventory']),
                        screen['foundation_terminal_state'],
                        screen['r1_task_spec_state'], offset, len(line)))
        stats = _scan(root, cfg, limit=limit, write=write)
        db.commit()
        items.close()
        scanned = stats['counts']['scanned']
        if full_scan and scanned != int(cfg['expected_members']):
            raise ValueError('full scan did not cover every frozen selected member')
        if full_scan and scanned < int(cfg['target']):
            raise ValueError('review package is below the 1,000,000 target')
        corpus_hash = file_hash(out / ITEMS)
        if full_scan:
            build_sharded_index(out / ITEMS, out / 'index',
                                corpus_sha256=corpus_hash,
                                n_shards=int(cfg['index_shards']),
                                log=lambda *a: None)
        dump(out / PROTOCOL, _protocol(root, cfg, scanned))
        dump(out / DECISION_SCHEMA, _decision_schema())
        _sheet(out / SHEET)
        dump(out / RULES, dict(
            schema_version=VERSION, run_id=run_id, full_scan=full_scan,
            target=int(cfg['target']), expected_members=int(cfg['expected_members']),
            index_shards=int(cfg['index_shards']),
            source='frozen selection.sqlite selected table, byte-addressed original rows',
            inclusion='every frozen selected member; internal three-layer screen '
                      'exclusions are retained as evidence, never counted as qualified',
            verification=['text SHA-256', 'span length', 'span within parent',
                          'parent full text verbatim', 'parent payload SHA-256',
                          'frozen selection field_signature', 'stable key set',
                          'item_sha256 replay'],
            semantic_review='not_performed', semantic_duplicate_recall='not_measured',
            agricultural_fact_accuracy='not_measured',
            human_review_performed=False, expert_verified=False,
            formal_R1_qualified=0, formal_R1_acceptance=False,
            strict_readiness_gate='unchanged; verify_data_readiness still exits 2',
            teacher_gate='RAED_TEACHER_ENABLED unchanged; no external data egress',
            note='A complete, uniformly formatted review artifact. Not qualified data.'))
        report = dict(
            schema_version=VERSION, run_id=run_id, full_scan=full_scan,
            scan_limit=int(limit), scanned=scanned,
            target=int(cfg['target']),
            above_target=max(0, scanned - int(cfg['target'])),
            counts=stats['counts'],
            by_cohort=stats['cohorts'], by_license=stats['licenses'],
            by_language=stats['languages'],
            distinct_normalized_texts=stats['distinct_normalized_texts'],
            exact_duplicate_rows=stats['exact_duplicate_rows'],
            selection_sha256=stats['selection_sha256'],
            corpus_sha256=stats['corpus_sha256'],
            review_items_bytes=(out / ITEMS).stat().st_size,
            review_items_sha256=corpus_hash,
            expert_reviews_imported=0,
            human_review_performed=False, expert_verified=False,
            formal_R1_qualified=0, formal_R1_acceptance=False,
            formal_R2_R4_completion=False,
            strict_readiness_gate='unchanged; verify_data_readiness still exits 2',
            external_data_egress=False, teacher_distillation=0,
            notice=('Complete review package only. No row is qualified, no expert '
                    'review exists, and no acceptance counter was changed.'))
        dump(out / REPORT, report)
        products = [p for p in sorted(out.rglob('*')) if p.is_file()]
        roles = {r: binding(root, out / dict(
            review_items=ITEMS, review_items_db=DB_NAME,
            review_protocol=PROTOCOL, review_sheet=SHEET)[r]) for r in ROLES}
        dump(out / INDEX, dict(schema_version=VERSION, run_id=run_id,
                               products=[dict(path=str(p.relative_to(root)), **{
                                   k: v for k, v in binding(root, p).items()
                                   if k != 'path'}) for p in products],
                               roles=roles, reports=list(REPORTS)))
        refs = [binding(root, root / config)]
        for key in INPUT_KEYS:
            refs.append(cfg[key])
        for name in POINTER_FILES:
            refs.append(cfg['pointers'][name])
            pointer = json.loads((root / cfg['pointers'][name]['path']).read_text())
            for value in pointer.values():
                if isinstance(value, dict) and all(
                        k in value for k in ('path', 'sha256', 'bytes', 'mtime_ns')):
                    refs.append(value)
        refs.append(binding(root, Path(__file__)))
        refs.append(binding(root, root / cfg['foundation_manifest']['path']))
        refs.append(binding(root, root / cfg['r1_manifest']['path']))
        refs = list({r['path']: r for r in refs}.values())
        large_paths = {cfg[k]['path'] for k in (
            'selection_database', 'foundation_database', 'r1_database')}
        small_refs = [r for r in refs if r['path'] not in large_paths]
        large_refs = [r for r in refs if r['path'] in large_paths]
        for ref in small_refs:
            verify_binding(root, ref)
        for ref in large_refs:
            _stat_verify(root, ref)
        outputs = [binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()]
        dump(out / 'manifest.json', dict(
            schema_version=VERSION, version=VERSION, run_id=run_id,
            full_scan=full_scan, scan_limit=int(limit),
            inputs=small_refs, large_inputs=large_refs, outputs=outputs,
            report=binding(root, out / REPORT), rules=binding(root, out / RULES),
            products=binding(root, out / INDEX),
            config=binding(root, root / config), producer=binding(root, Path(__file__))))
        return out / 'manifest.json'
    finally:
        db.close()
        if not items.closed:
            items.close()


def verify(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    m = json.loads(path.read_text(encoding='utf-8'))
    if m.get('schema_version') != VERSION:
        raise ValueError('unknown expert review package release')
    for ref in m['inputs'] + m['large_inputs'] + m['outputs']:
        verify_binding(root, ref)
    cfg = json.loads((root / m['config']['path']).read_text(encoding='utf-8'))
    report = json.loads((root / m['report']['path']).read_text(encoding='utf-8'))
    db = sqlite3.connect((path.parent / DB_NAME).as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    seen = 0
    ids = set()
    try:
        def check(ordinal, cid, item):
            nonlocal seen
            saved = db.execute('SELECT * FROM items WHERE ordinal=?', (ordinal,)).fetchone()
            if saved is None or saved['chunk_id'] != cid:
                raise ValueError('review item database coverage differs: ' + cid)
            if saved['review_item_id'] != item['review_item_id'] \
                    or saved['item_sha256'] != item['item_sha256']:
                raise ValueError('review item signature differs: ' + cid)
            if item['item_sha256'] != item_signature(item):
                raise ValueError('review item hash replay failed: ' + cid)
            seen += 1
            ids.add(cid)
        stats = _scan(root, cfg, limit=int(m.get('scan_limit', 0)), write=check)
        if seen != stats['counts']['scanned']:
            raise ValueError('replay coverage differs')
        total = db.execute('SELECT count(*) FROM items').fetchone()[0]
        if total != seen or total != report['scanned']:
            raise ValueError('review item count differs from report')
        cursor = db.execute(
            'SELECT ordinal,byte_offset,byte_length,review_item_id,item_sha256 '
            'FROM items ORDER BY ordinal')
        with (path.parent / ITEMS).open('rb') as fh:
            checked = 0
            while True:
                offset = fh.tell()
                raw = fh.readline()
                if not raw:
                    break
                checked += 1
                saved = cursor.fetchone()
                if saved is None:
                    raise ValueError('export has more rows than the review database')
                if saved['ordinal'] != checked or saved['byte_offset'] != offset \
                        or saved['byte_length'] != len(raw):
                    raise ValueError('export byte addressing differs')
                item = json.loads(raw.decode('utf-8'))
                if set(item) != EXPECTED_KEYS or item['ordinal'] != checked:
                    raise ValueError('exported item key set or ordinal differs')
                if item['review_item_id'] != saved['review_item_id'] \
                        or item['item_sha256'] != saved['item_sha256']:
                    raise ValueError('exported item identity differs')
                if item['item_sha256'] != item_signature(item):
                    raise ValueError('exported item hash differs')
                if item['schema_version'] != VERSION \
                        or item['review_status'] != 'pending_expert_review':
                    raise ValueError('exported item status differs')
                if any(v is not None for k, v in item['expert_review'].items()
                       if k not in ('criteria', 'dose_fields', 'evidence_spans')):
                    raise ValueError('export contains an invented expert review')
                if any(v['decision'] is not None
                       for v in item['expert_review']['criteria'].values()):
                    raise ValueError('export contains an invented criterion decision')
                if any(item['status_flags'][k] for k in (
                        'human_review_performed', 'expert_verified',
                        'formal_R1_qualified', 'formal_R1_acceptance',
                        'teacher_distillation', 'external_data_egress')):
                    raise ValueError('export contains an acceptance flag')
            if cursor.fetchone() is not None or checked != total:
                raise ValueError('exported review item count differs')
        if file_hash(path.parent / ITEMS) != report['review_items_sha256']:
            raise ValueError('exported review items bytes changed')
        if report['full_scan']:
            if total != int(cfg['expected_members']):
                raise ValueError('full scan must cover every frozen selected member')
            if total < int(cfg['target']):
                raise ValueError('review package is below the 1,000,000 target')
            index = ShardedBM25Index(path.parent / 'index')
            try:
                members = set()
                for shard in index._connections():
                    for cid, in shard.execute('SELECT chunk_id FROM docs'):
                        members.add(cid)
                if members != ids or len(members) != total:
                    raise ValueError('physical index membership differs from review items')
            finally:
                index.close()
        elif (path.parent / 'index').exists():
            raise ValueError('partial scan must not publish a physical index')
        return dict(status='ready', scanned=total, target=report['target'],
                    above_target=report['above_target'], full_scan=report['full_scan'],
                    actual_index_members=total if report['full_scan'] else 0,
                    distinct_normalized_texts=report['distinct_normalized_texts'],
                    expert_reviews_imported=0, human_review_performed=False,
                    expert_verified=False, formal_R1_qualified=0,
                    formal_R1_acceptance=False,
                    strict_readiness_gate='unchanged')
    finally:
        db.close()


def checked_ref(root):
    """Fail-closed active pointer check; never fall back to an unverified path."""
    root = Path(root).resolve()
    ptr = root / 'data/manifests' / POINTER
    if not ptr.is_file():
        raise ValueError('expert review package is not activated')
    data = json.loads(ptr.read_text(encoding='utf-8'))
    if data.get('schema_version') != SCHEMA:
        raise ValueError('unknown active expert review package pointer')
    ref = data.get('manifest')
    if not isinstance(ref, dict) or not all(
            k in ref for k in ('path', 'sha256', 'bytes', 'mtime_ns')):
        raise ValueError('malformed active expert review package pointer')
    verify_binding(root, ref)
    return ref


def active(root):
    return checked_ref(root)['path']


def activate(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    result = verify(root, path)
    if not result['full_scan']:
        raise ValueError('partial scan cannot be activated')
    atomic_json(root / 'data/manifests' / POINTER,
                dict(schema_version=SCHEMA, manifest=binding(root, path),
                     verified=result))
    return result


class Package:
    """Read-only consumer over the activated, hash-bound review package."""
    def __init__(self, root, manifest_ref=None):
        self.root = Path(root).resolve()
        ref = checked_ref(self.root)
        if manifest_ref is not None and manifest_ref != ref:
            raise ValueError('review package manifest reference is not the active one')
        path = self.root / ref['path']
        self.m = json.loads(path.read_text(encoding='utf-8'))
        if self.m.get('schema_version') != VERSION or not self.m.get('full_scan'):
            raise ValueError('invalid expert review package release')
        for r in self.m['inputs']:
            verify_binding(self.root, r)
        for r in self.m['large_inputs'] + self.m['outputs']:
            _stat_verify(self.root, r)
        self.base = path.parent
        self.outputs = {r['path']: r for r in self.m['outputs']}
        self.report = json.loads((self.base / REPORT).read_text(encoding='utf-8'))
        self.protocol = json.loads((self.base / PROTOCOL).read_text(encoding='utf-8'))
        self.view = digest([self.m['inputs'], self.m['large_inputs'],
                            self.m['outputs']])
        self.db = sqlite3.connect((self.base / DB_NAME).as_uri() + '?mode=ro', uri=True)
        self.db.row_factory = sqlite3.Row
        self.n = self.db.execute('SELECT count(*) FROM items').fetchone()[0]

    def close(self):
        self.db.close()

    def summary(self):
        return dict(view=self.view, run_id=self.m['run_id'], scanned=self.n,
                    target=self.report['target'],
                    above_target=self.report['above_target'],
                    counts=self.report['counts'],
                    by_language=self.report['by_language'],
                    by_license=self.report['by_license'],
                    distinct_normalized_texts=self.report['distinct_normalized_texts'],
                    exact_duplicate_rows=self.report['exact_duplicate_rows'],
                    review_items_bytes=self.report['review_items_bytes'],
                    expert_reviews_imported=0, human_review_performed=False,
                    expert_verified=False, formal_R1_qualified=0,
                    formal_R1_acceptance=False, roles=list(ROLES),
                    reports=list(REPORTS))

    def query(self, cohort='', r1_state='', language='', limit=10, after=0):
        if type(limit) is not int or not 1 <= limit <= 20 \
                or type(after) is not int or after < 0:
            raise ValueError('invalid review package page')
        where, args = [], []
        for column, value in (('cohort', cohort), ('r1_state', r1_state),
                              ('language', language)):
            if value:
                if not re.fullmatch('[A-Za-z0-9_.\\-]{1,120}', value):
                    raise ValueError('invalid filter')
                where.append(column + '=?')
                args.append(value)
        clause = (' WHERE ' + ' AND '.join(where)) if where else ''
        total = self.db.execute('SELECT count(*) FROM items' + clause, args).fetchone()[0]
        rows = self.db.execute('SELECT * FROM items' + clause +
                               ' ORDER BY ordinal LIMIT ? OFFSET ?',
                               args + [limit, after]).fetchall()
        return dict(total=total, cursor=after,
                    next_cursor=after + len(rows) if len(rows) == limit else None,
                    items=[dict(r) for r in rows])

    def detail(self, ordinal):
        if type(ordinal) is not int or ordinal < 1:
            raise ValueError('invalid review item ordinal')
        r = self.db.execute('SELECT * FROM items WHERE ordinal=?', (ordinal,)).fetchone()
        if r is None:
            raise ValueError('ordinal is outside the review package')
        with (self.base / ITEMS).open('rb') as fh:
            fh.seek(r['byte_offset'])
            item = json.loads(fh.read(r['byte_length']).decode('utf-8'))
        if item['item_sha256'] != r['item_sha256'] \
                or item['item_sha256'] != item_signature(item):
            raise ValueError('review item bytes changed')
        return item

    def export(self, role):
        if role not in ROLES:
            raise ValueError('unknown expert review package export role')
        name = dict(review_items=ITEMS, review_items_db=DB_NAME,
                    review_protocol=PROTOCOL, review_sheet=SHEET)[role]
        path = self.base / name
        rel = str(path.relative_to(self.root))
        if rel not in self.outputs or file_hash(path) != self.outputs[rel]['sha256']:
            raise ValueError('review package export binding changed')
        return path

    def batches(self, batch_size=64):
        if type(batch_size) is not int or not 1 <= batch_size <= 4096:
            raise ValueError('invalid review package batch size')
        with (self.base / ITEMS).open(encoding='utf-8') as fh:
            batch = []
            for line in fh:
                batch.append(json.loads(line))
                if len(batch) == batch_size:
                    yield batch
                    batch = []
            if batch:
                yield batch

    def review_batch(self, offset, limit):
        """Byte-addressed slice for handing a bounded batch to one reviewer."""
        if type(offset) is not int or offset < 0 \
                or type(limit) is not int or not 1 <= limit <= 50000:
            raise ValueError('invalid review batch window')
        rows = self.db.execute('SELECT byte_offset,byte_length FROM items '
                               'WHERE ordinal>? AND ordinal<=? ORDER BY ordinal',
                               (offset, offset + limit)).fetchall()
        with (self.base / ITEMS).open('rb') as fh:
            for r in rows:
                fh.seek(r['byte_offset'])
                yield json.loads(fh.read(r['byte_length']).decode('utf-8'))


DEFAULT_ROSTER = ('data/processed/quality-review/r1-zh-screen-20261104-01/'
                  'roster.json')


def import_decisions(root, decisions, out, roster=None):
    """Import real expert decisions. Fail closed on any missing accountability.

    This never edits the review package and never grants formal R1 acceptance.
    With the current frozen empty roster every submitted decision is rejected.
    """
    root = Path(root).resolve()
    pkg = Package(root)
    try:
        roster_path = Path(roster) if roster else root / DEFAULT_ROSTER
        people = {}
        if roster_path.is_file():
            roster_data = json.loads(roster_path.read_text(encoding='utf-8'))
            if roster_data.get('synthetic') is True:
                raise ValueError('synthetic reviewer roster is not acceptable')
            people = roster_data.get('people') or {}
        counts = Counter()
        reasons = Counter()
        accepted_ids = []
        with Path(decisions).open(encoding='utf-8') as fh:
            for line in fh:
                if not line.strip():
                    continue
                counts['read'] += 1
                d = json.loads(line)
                rid = d.get('review_item_id')
                sig = d.get('item_sha256')
                if not rid or not sig:
                    reasons['missing_identity'] += 1
                    counts['rejected'] += 1
                    continue
                saved = pkg.db.execute(
                    'SELECT chunk_id,item_sha256 FROM items WHERE review_item_id=?',
                    (rid,)).fetchone()
                if saved is None or saved['item_sha256'] != sig \
                        or saved['chunk_id'] != d.get('chunk_id'):
                    reasons['item_signature_mismatch'] += 1
                    counts['rejected'] += 1
                    continue
                if d.get('decision') not in REVIEW_DECISION_VALUES:
                    reasons['invalid_decision'] += 1
                    counts['rejected'] += 1
                    continue
                criteria = d.get('criteria') or {}
                if set(criteria) != set(CRITERIA) or any(
                        (criteria.get(n) or {}).get('decision')
                        not in CRITERION_DECISION_VALUES or
                        not (criteria.get(n) or {}).get('basis')
                        for n in CRITERIA):
                    reasons['incomplete_8_criteria'] += 1
                    counts['rejected'] += 1
                    continue
                reviewer = d.get('reviewer_id')
                person = people.get(reviewer) if reviewer else None
                if (not person or person.get('role') != 'domain_expert'
                        or not person.get('authorization_evidence')
                        or not person.get('independent_identity_ref')
                        or d.get('reviewer_role') != 'domain_expert'
                        or not d.get('reviewer_authorization_evidence')
                        or not d.get('reviewed_at')):
                    reasons['reviewer_not_in_accountable_roster'] += 1
                    counts['rejected'] += 1
                    continue
                counts['accepted'] += 1
                accepted_ids.append(rid)
        report = dict(
            schema_version=VERSION + '-import-report',
            view=pkg.view, run_id=pkg.m['run_id'],
            decisions_source=str(Path(decisions).resolve()),
            roster_path=str(roster_path), roster_people=len(people),
            read=int(counts['read']), accepted=int(counts['accepted']),
            rejected=int(counts['rejected']), rejection_reasons=dict(reasons),
            accepted_review_item_ids=accepted_ids,
            human_review_performed=bool(counts['accepted']),
            expert_verified=False, formal_R1_qualified=0,
            formal_R1_acceptance=False,
            strict_readiness_gate='unchanged; verify_data_readiness still exits 2',
            notice=('Import validates accountable review evidence only. It does '
                    'not qualify any fragment, does not change the review package, '
                    'and does not grant R1-R4 acceptance.'))
        dump(Path(out), report)
        return report
    finally:
        pkg.close()
