"""Unified, per-purpose usable-data foundation delivery.

Turns the existing frozen full-corpus qualification (802,956 real candidate
rows), per-source six-purpose rights decisions, the immutable topic-scope mask,
frozen lexical near-duplicate relations and evaluation reservations into one
consumable release: queryable SQLite, streamable JSONL, real terminal-state ID
lists, inventory/rights/traceability/leakage/evaluation reports and a single
delivery index.

This is an engineering/use-rule release. It does NOT grant formal R1-R4
acceptance: every row keeps formal_R1_qualified=false, human_review_performed
=false and an explicit review status. Unknown purposes stay unknown.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sqlite3

from .acquisition import lease
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, file_hash
from .data_pipeline.inventory import atomic_json
from .selection_view import json_rows

VERSION = 'data-foundation-delivery-v1'
POINTER = 'active-data-foundation.json'
SCHEMA = 'active-data-foundation-v1'
MEMBERS_DB = 'purpose-qualification.sqlite'
MEMBERS_JSONL = 'purpose-qualification.jsonl'
PURPOSES = ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')
STATES = ('accepted_auto', 'quarantine', 'metadata_only', 'duplicate_linked')
LIST_FILES = {
    'accepted_auto': 'accepted-ids.jsonl',
    'quarantine': 'quarantine-ids.jsonl',
    'metadata_only': 'metadata-only-ids.jsonl',
    'duplicate_linked': 'duplicate-linked-ids.jsonl',
}
ROLES = dict(members=MEMBERS_JSONL, accepted_ids=LIST_FILES['accepted_auto'],
             quarantine_ids=LIST_FILES['quarantine'], metadata_only_ids=LIST_FILES['metadata_only'],
             duplicate_linked_ids=LIST_FILES['duplicate_linked'])
INPUT_KEYS = ('qualification_manifest', 'rights_decisions', 'lexical_clusters',
              'lexical_relations', 'topic_manifest', 'reservations_manifest', 'readiness_report')
REPORTS = ('data-inventory.json', 'rights-report.json', 'traceability.json',
           'quality-revision.json', 'split-leakage.json', 'evaluation-foundation.json',
           'report.json', 'delivery-index.json')
INTERFACES = (
    'scripts/build_retrieval_review_pool.py',
    'scripts/freeze_consultation_queries.py',
    'scripts/import_consultation_reviews.py',
    'scripts/audit_consultation_annotations.py',
    'scripts/build_pesticide_source_review.py',
    'scripts/audit_distillation_samples.py',
    'scripts/verify_data_readiness.py',
)
META_REASONS = {'not_production_index_family', 'insufficient_standalone_information'}
REVIEW_REASONS = {'safety_or_sensitive_scope_requires_review', 'language_review_pending',
                  'semantic_review_uncalibrated'}


def load(root, config):
    root = Path(root).resolve()
    cfg = json.loads(Path(config).read_text())
    if cfg.get('schema_version') != VERSION:
        raise ValueError('unknown data foundation contract')
    for key in INPUT_KEYS:
        verify_binding(root, cfg[key])
    qm = json.loads((root / cfg['qualification_manifest']['path']).read_text())
    for ref in qm['outputs']:
        verify_binding(root, ref)
    qdb = (root / cfg['qualification_manifest']['path']).parent / 'qualification.sqlite'
    if not qdb.is_file():
        raise ValueError('frozen qualification database missing')
    tm = json.loads((root / cfg['topic_manifest']['path']).read_text())
    if tm.get('schema_version') != 'agri-topic-scope-v1' or tm.get('formal_R1_granted') is not False:
        raise ValueError('topic scope inventory changed')
    for ref in tm['outputs']:
        verify_binding(root, ref)
    return root, cfg, qdb, qm, tm


def rights_index(root, cfg):
    decisions = list(json_rows(root / cfg['rights_decisions']['path']))
    return {row['source_id']: row for row in decisions}, len(decisions)


def topic_index(root, tm):
    ref = next((r for r in tm['outputs'] if Path(r['path']).name == 'candidate-flagged.jsonl'), None)
    if ref is None:
        raise ValueError('immutable topic candidate mask export missing')
    rows = list(json_rows(root / ref['path']))
    return {r['chunk_id'] for r in rows}, len(rows)


def duplicate_index(root, cfg):
    """Only real frozen lexical relations without number/condition differences."""
    linked = {}
    for row in json_rows(root / cfg['lexical_relations']['path']):
        if row.get('number_or_condition_difference'):
            continue
        linked[row['right_chunk_id']] = dict(canonical_chunk_id=row['left_chunk_id'],
                                             hamming_distance=row['hamming_distance'],
                                             relation=row['relation'],
                                             basis='frozen_lexical_near_relation_not_factual_equivalence')
    return linked


def cluster_stats(root, cfg):
    total = 0; multi = 0; cross = 0; clusters = set()
    for row in json_rows(root / cfg['lexical_clusters']['path']):
        total += 1
        if row.get('component_records', 1) > 1:
            multi += 1; clusters.add(row['lexical_family_cluster_id'])
            if row.get('potential_cross_split'):
                cross += 1
    return dict(members=total, multi_member_records=multi, clusters=len(clusters),
                potential_cross_split_members=cross)


def reserved_families(root, cfg):
    m = json.loads((root / cfg['reservations_manifest']['path']).read_text())
    families = set(m['families'])
    if m.get('formal_gold_granted') is not False or m.get('family_count') != len(families):
        raise ValueError('evaluation reservation list is not the frozen conservative union')
    return families


def decide(row, rights, topic, linked, reserved):
    cid = row['cid']
    reasons = set(json.loads(row['reasons'] or '[]'))
    safety = json.loads(row['safety'] or '[]')
    lang = json.loads(row['language'] or '{}')
    source = rights.get(row['source_id'])
    purposes = {p: ('yes' if source and source['purposes'][p]['eligible'] else 'unknown') for p in PURPOSES}
    evidence = ['official_source_decision_checked', 'structured_rule_checked',
                'content_hash_binding_checked'] if source else ['unresolved']
    hard_quarantine = cid in topic or row['family'] in reserved or bool(reasons & REVIEW_REASONS)
    if hard_quarantine or (row['status'] == 'quarantine' and not (reasons & META_REASONS)):
        state = 'quarantine'
        basis = 'structured_rule_checked'
        extra = (['topic_subject_scope_quarantine'] if cid in topic else []) + \
                (['evaluation_source_family_reserved'] if row['family'] in reserved else [])
        all_reasons = sorted(reasons | set(extra))
        purposes = {p: 'unknown' for p in PURPOSES}
    elif row['status'] == 'quarantine':
        state = 'metadata_only'
        basis = 'structured_rule_checked'
        all_reasons = sorted(reasons)
        purposes = {p: ('yes' if p == 'download' and purposes[p] == 'yes' else 'unknown') for p in PURPOSES}
    elif cid in linked:
        state = 'duplicate_linked'
        basis = 'frozen_lexical_near_relation_checked'
        all_reasons = sorted(reasons)
        purposes = {p: ('unknown' if p in ('train', 'distill', 'redistribute', 'external_teacher') else purposes[p]) for p in PURPOSES}
    else:
        state = 'accepted_auto'
        basis = 'structured_rule_checked'
        all_reasons = sorted(reasons)
        purposes = {p: ('yes' if p in ('download', 'index') and purposes[p] == 'yes' else 'unknown') for p in PURPOSES}
    record = dict(chunk_id=cid, pkey=row['pkey'], cohort=row['cohort'], source_id=row['source_id'],
                  source_family=row['family'], split=row['split'], text_sha256=row['text_sha'],
                  row_sha256=row['row_sha'], permission_ref=row['permission_ref'],
                  terminal_state=state, purposes=purposes, reasons=all_reasons,
                  safety_findings=safety, language_status=lang.get('status'),
                  language_conflict=bool(lang.get('conflict')),
                  evidence_basis=sorted(set(evidence + [basis])),
                  decision_method=basis, topic_scope_quarantined=cid in topic,
                  topic_mask_source='candidate-flagged.jsonl:chunk_id',
                  evaluation_reserved_family=row['family'] in reserved,
                  duplicate_relation=linked.get(cid), quality_status=row['status'],
                  review_status='unresolved' if row['status'] == 'pending_semantic_validation' else 'quarantined',
                  formal_R1_qualified=False, human_review_performed=False, expert_verified=False,
                  teacher_distillation=False, schema_version=VERSION)
    record['record_sha256'] = digest(record)
    return record


def rows(qdb):
    db = sqlite3.connect(qdb.as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    try:
        for r in db.execute('SELECT * FROM chunks ORDER BY ordinal'):
            yield dict(r)
    finally:
        db.close()


def inventory(root, qdb, cfg):
    """Real file-level inventory plus the actual row populations of active roles."""
    root = Path(root)
    groups = {}
    for name in ('raw', 'processed', 'interim', 'eval', 'manifests', 'quarantine', 'fixtures'):
        base = root / 'data' / name
        if not base.is_dir():
            groups[name] = dict(present=False); continue
        files = 0; total = 0; kinds = Counter()
        for p in base.rglob('*'):
            if not p.is_file():
                continue
            files += 1
            try:
                total += p.stat().st_size
            except OSError:
                pass
            kinds[p.suffix.lower() or '(none)'] += 1
        groups[name] = dict(present=True, files=files, bytes=total, by_extension=dict(kinds.most_common(12)))
    db = sqlite3.connect(qdb.as_uri() + '?mode=ro', uri=True)
    try:
        populations = dict(chunks=db.execute('SELECT count(*) FROM chunks').fetchone()[0],
                           distinct_families=db.execute('SELECT count(DISTINCT family) FROM chunks').fetchone()[0],
                           distinct_cohorts=db.execute('SELECT count(DISTINCT cohort) FROM chunks').fetchone()[0],
                           distinct_permission_refs=db.execute('SELECT count(DISTINCT permission_ref) FROM chunks').fetchone()[0],
                           sources=db.execute('SELECT count(*) FROM sources').fetchone()[0],
                           exact_duplicate_groups=db.execute('SELECT count(*) FROM (SELECT text_sha FROM chunks GROUP BY text_sha HAVING count(*)>1)').fetchone()[0])
    finally:
        db.close()
    return dict(schema_version=VERSION, groups=groups, qualification_populations=populations,
                note='Snapshot at build time: file-level inventory of the controlled local data tree plus real row/unique-ID counts. Derived exports of the same batch are never summed into a knowledge count.')


def traceability(root):
    pointers = {}; mismatch = []
    for p in sorted((root / 'data/manifests').glob('active-*.json')):
        d = json.loads(p.read_text())
        ref = d.get('manifest')
        if not isinstance(ref, dict) or 'path' not in ref:
            continue
        path = root / ref['path']
        present = path.is_file()
        actual = file_hash(path) if present else None
        ok_sha = actual == ref['sha256']
        ok_bytes = present and ref.get('bytes') == path.stat().st_size
        if not (present and ok_sha and ok_bytes):
            mismatch.append(dict(pointer=p.name, path=ref['path'], sha_matches=ok_sha, bytes_match=ok_bytes))
        pointers[p.name] = dict(path=ref['path'], sha256=ref['sha256'], declared_bytes=ref.get('bytes'),
                                actual_bytes=path.stat().st_size if present else None,
                                hash_verified=ok_sha, bytes_verified=ok_bytes, present=present)
    return dict(schema_version=VERSION, layers=[
        dict(layer='original', example='data/raw/external/pmc/**/xml/*.xml', binding='source_hash + upstream_locator.path'),
        dict(layer='normalized_record', example='data/quarantine/full-unification/*/state.sqlite', binding='parent_reference + parent_payload_sha256'),
        dict(layer='parent_document', example='selection.sqlite metadata[pkey]', binding='selection_sha256 + parent_chars'),
        dict(layer='chunk', example='qualification.sqlite chunks', binding='cid + text_sha + row_sha'),
        dict(layer='definition_or_qa', example='source-bound-training / typed-definition-training', binding='active-source-bound-training.json'),
        dict(layer='training', example='paragraph-cpt cpt-train.jsonl', binding='active-paragraph-cpt.json'),
        dict(layer='evaluation', example='r4 candidates / retrieval annotation', binding='active-r4-candidates.json'),
        dict(layer='physical_index', example='acquisition-release/*/index', binding='active-consolidated-index.json'),
    ], active_pointers=pointers, pointer_count=len(pointers), mismatches=mismatch,
        checks=dict(all_active_manifest_hashes_and_bytes_verified=not mismatch,
                    note='Every active pointer is checked against the real file hash and byte size at build time. A mismatch fails the build; there is no empty fallback.'))


def _lists(out):
    return {s: (out / LIST_FILES[s]).open('x', encoding='utf-8') for s in STATES}


def build(root, config, run_id):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid data foundation run id')
    root = Path(root).resolve()
    with lease(root / 'data/interim' / run_id / '_worker.lock'):
        root, cfg, qdb, qm, tm = load(root, config)
        if any(not (root / p).is_file() for p in INTERFACES):
            raise ValueError('declared review/distillation interface script missing')
        out = root / 'data/processed/data-foundation' / run_id
        if (out / 'manifest.json').exists():
            raise ValueError('immutable data foundation release exists')
        out.mkdir(parents=True, exist_ok=True)
        rights, rights_rows = rights_index(root, cfg)
        topic, topic_rows = topic_index(root, tm)
        linked = duplicate_index(root, cfg)
        reserved = reserved_families(root, cfg)
        stats = cluster_stats(root, cfg)
        db = sqlite3.connect(out / MEMBERS_DB)
        db.executescript('CREATE TABLE members(cid TEXT PRIMARY KEY,pkey TEXT,cohort TEXT,source_id TEXT,family TEXT,split TEXT,'
                         'terminal_state TEXT,purposes TEXT,reasons TEXT,record_sha256 TEXT,payload BLOB);'
                         'CREATE INDEX state_idx ON members(terminal_state);CREATE INDEX family_idx ON members(family);'
                         'CREATE INDEX split_idx ON members(split);')
        lists = _lists(out)
        counts = Counter(); purpose_counts = Counter(); split_state = defaultdict(Counter)
        families = set(); cohorts = set(); ids = set(); topic_hits = 0; reserved_hits = 0
        try:
            with (out / MEMBERS_JSONL).open('x', encoding='utf-8') as f:
                for raw in rows(qdb):
                    rec = decide(raw, rights, topic, linked, reserved)
                    f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + '\n')
                    state = rec['terminal_state']
                    counts[state] += 1; counts['scanned'] += 1
                    split_state[rec['split']][state] += 1
                    families.add(rec['source_family']); cohorts.add(rec['cohort']); ids.add(rec['chunk_id'])
                    if rec['topic_scope_quarantined']:
                        topic_hits += 1
                        if state != 'quarantine':
                            raise ValueError('topic mask member escaped quarantine')
                    if rec['evaluation_reserved_family']:
                        reserved_hits += 1
                    for p, v in rec['purposes'].items():
                        if v == 'yes':
                            purpose_counts[p] += 1
                    lists[state].write(json.dumps(dict(chunk_id=rec['chunk_id'], terminal_state=state,
                                                       record_sha256=rec['record_sha256']), ensure_ascii=False, sort_keys=True) + '\n')
                    db.execute('INSERT INTO members VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                               (rec['chunk_id'], rec['pkey'], rec['cohort'], rec['source_id'], rec['source_family'],
                                rec['split'], state, json.dumps(rec['purposes'], sort_keys=True),
                                json.dumps(rec['reasons']), rec['record_sha256'],
                                json.dumps(rec, ensure_ascii=False, sort_keys=True).encode()))
            db.commit()
            if (counts['scanned'] == 0 or len(ids) != counts['scanned']
                    or any(counts[s] == 0 for s in STATES)):
                raise ValueError('refusing empty, duplicated or missing-terminal-state population')
            if topic_hits != len(topic) or topic_rows != len(topic):
                raise ValueError('immutable topic mask does not reach the qualification population')
        finally:
            for h in lists.values():
                h.close()
            db.close()
        dump(out / 'data-inventory.json', inventory(root, qdb, cfg))
        dump(out / 'rights-report.json', dict(schema_version=VERSION, source_decision_rows=rights_rows,
             distinct_sources=len(rights), purposes=list(PURPOSES), by_purpose_yes=dict(purpose_counts),
             source_level_eligible=dict(Counter(p + ':eligible' for r in rights.values()
                                                for p, v in r['purposes'].items() if v['eligible'])),
             unknown_rule='unknown purposes stay quarantine; index=yes never implies train/distill/external_teacher=yes',
             human_review_performed=False, expert_verified=False,
             decisions_file=cfg['rights_decisions']['path'],
             note='Per-source six-purpose decisions with official evidence refs, reviewer identity and review due dates in the source file. Row-level purposes are stricter: pending semantic validation keeps train/distill/redistribute/external_teacher unknown.'))
        tr = traceability(root)
        if tr['mismatches']:
            raise ValueError('active manifest pointer hash/bytes mismatch: ' + repr(tr['mismatches']))
        dump(out / 'traceability.json', tr)
        qreport = json.loads((qdb.parent / 'report.json').read_text())
        treport = json.loads(((root / tm['outputs'][0]['path']).parent / 'report.json').read_text())
        dump(out / 'quality-revision.json', dict(schema_version=VERSION,
             topic_scope=dict(version='agri-topic-scope-v1', scanned=treport['scanned'],
                              quarantined=treport['quarantined'],
                              retained_with_ambiguity=treport['retained_with_ambiguity'],
                              retained_counterexamples=treport['retained_counterexamples'],
                              candidate_members_quarantined=treport['candidate_view']['quarantined_candidate_members'],
                              qualification_rows_masked=topic_hits,
                              propagation=treport['propagation'], manifest=cfg['topic_manifest']['path']),
             language=dict(qualification_counts=qreport['counts'], language_issues='language-issues.jsonl',
                           status='inherited_uncalibrated; no independent language gold'),
             conditions=dict(status='frozen parent metadata inheritance only; null keeps an explicit missing reason',
                             source='selection_view.parent_fields'),
             chunking=dict(status='frozen selected spans; no locked model tokenizer or packing'),
             numeric_markup=dict(status='JATS math risk mask active; mathematical semantics not measured'),
             coverage=dict(scanned=counts['scanned'], rules='declared rule surface only',
                           false_delete_rate='not_measured', false_negative_rate='not_measured',
                           semantic_recall='not_measured'),
             human_review_performed=False, expert_verified=False))
        dump(out / 'split-leakage.json', dict(schema_version=VERSION,
             reserved_families=len(reserved), reserved_family_rows_quarantined=reserved_hits,
             reserved_manifest=cfg['reservations_manifest']['path'],
             distinct_source_families=len(families), cohorts=len(cohorts),
             split_state={k: dict(v) for k, v in split_state.items()},
             lexical_clusters=stats, duplicate_linked_relations=len(linked),
             relations_with_number_or_condition_difference=sum(
                 1 for r in json_rows(root / cfg['lexical_relations']['path']) if r.get('number_or_condition_difference')),
             semantic_duplicate_recall='not_measured',
             note='Source family and near-duplicate split precedes derivation. Reserved families come from the active conservative union; a missing list fails the build.'))
        readiness = json.loads((root / cfg['readiness_report']['path']).read_text())
        r2 = readiness.get('report', readiness).get('R2', {})
        r4 = readiness.get('report', readiness).get('R4', {})
        dump(out / 'evaluation-foundation.json', dict(schema_version=VERSION,
             R1=dict(formal_qualified=0, target=1000000, status='in_progress'),
             R2=dict(dev_query_candidates=r2.get('dev_queries'), test_query_candidates=r2.get('test_query_candidates'),
                     relationships=r2.get('relationships'), expert_qrels=r2.get('reviewed_queries'),
                     hit_at_5=r2.get('hit_at_5'), confidence_interval=r2.get('confidence_interval'),
                     status='not_measured'),
             R3=dict(formal_samples=0, teacher_gate='RAED_TEACHER_ENABLED unchanged by this release',
                     grounding_rate=None, status='blocked_by_rights'),
             R4=dict(candidates=r4.get('candidates'), dimensions=r4.get('dimensions'),
                     pesticide_candidates=r4.get('pesticide_candidates'), formal=r4.get('formal'),
                     expert_reviewed=r4.get('expert_reviewed'), status='pending_expert_review'),
             interfaces=[dict(path=p, present=True, scope='engineering review/import/audit entry; no expert identities or fabricated qrels') for p in INTERFACES],
             readiness_report=cfg['readiness_report']['path'],
             note='Engineering review packages and interfaces exist; no fabricated expert identity, qrels, teacher generation or formal counts.'))
        report = dict(schema_version=VERSION, run_id=run_id, status='ready',
                      scanned=counts['scanned'], by_terminal_state={s: counts[s] for s in STATES},
                      by_purpose_yes=dict(purpose_counts), by_split={k: dict(v) for k, v in split_state.items()},
                      distinct_chunk_ids=len(ids), distinct_source_families=len(families), cohorts=len(cohorts),
                      source_decision_rows=rights_rows, distinct_rights_sources=len(rights),
                      topic_quarantined_candidate_members=topic_rows,
                      topic_mask_reached_qualification_rows=topic_hits,
                      reserved_families=len(reserved), reserved_family_rows_quarantined=reserved_hits,
                      duplicate_linked_relations=len(linked),
                      formal_R1_qualified=0, human_review_performed=False, expert_verified=0,
                      teacher_distillation=0, formal_R1_R4_completion=False,
                      notice='逐用途规则可用的工程交付；不是正式R1–R4验收、专家事实审核或教师蒸馏。')
        dump(out / 'report.json', report)
        index_products = [binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()]
        dump(out / 'delivery-index.json', dict(schema_version=VERSION, run_id=run_id,
             report=binding(root, out / 'report.json'), products=index_products,
             roles={k: dict(file=v, purpose='stream download / bounded batch load') for k, v in ROLES.items()},
             reports=list(REPORTS[:-1]),
             query=dict(sqlite=MEMBERS_DB, cli='scripts/data_foundation.py query --state accepted_auto --limit 10',
                        api='/api/data-foundation-records?state=accepted_auto'),
             note='Single index for every product present at index time; each product carries exact bytes/mtime/SHA-256.'))
        products = [binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()]
        refs = [cfg[k] for k in INPUT_KEYS] + qm['outputs'] + tm['outputs']
        refs += [binding(root, Path(config).resolve()), binding(root, Path(__file__).resolve())]
        refs = list({r['path']: r for r in refs}.values())
        for ref in refs:
            verify_binding(root, ref)
        dump(out / 'manifest.json', dict(schema_version=VERSION, run_id=run_id,
             config=binding(root, Path(config).resolve()), inputs=refs, outputs=products,
             report=binding(root, out / 'report.json'), formal_R1_granted=False))
        return out / 'manifest.json'


def verify(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    m = json.loads(path.read_text())
    if m.get('schema_version') != VERSION or m.get('formal_R1_granted') is not False:
        raise ValueError('unknown data foundation release')
    out = path.parent
    for ref in m['inputs'] + m['outputs']:
        verify_binding(root, ref)
    if {r['path'] for r in m['outputs']} != {str(p.relative_to(root)) for p in out.rglob('*') if p.is_file() and p != path}:
        raise ValueError('unbound data foundation output')
    root, cfg, qdb, qm, tm = load(root, root / m['config']['path'])
    rights, rights_rows = rights_index(root, cfg)
    topic, topic_rows = topic_index(root, tm)
    linked = duplicate_index(root, cfg); reserved = reserved_families(root, cfg)
    counts = Counter(); ids = set(); purpose_counts = Counter(); topic_hits = 0
    got = json_rows(out / MEMBERS_JSONL)
    for raw in rows(qdb):
        want = decide(raw, rights, topic, linked, reserved)
        if next(got, None) != want:
            raise ValueError('per-purpose qualification replay differs')
        counts[want['terminal_state']] += 1; counts['scanned'] += 1; ids.add(want['chunk_id'])
        topic_hits += want['topic_scope_quarantined']
        for p, v in want['purposes'].items():
            if v == 'yes':
                purpose_counts[p] += 1
    if next(got, None) is not None:
        raise ValueError('extra qualification export rows')
    db = sqlite3.connect((out / MEMBERS_DB).as_uri() + '?mode=ro', uri=True)
    try:
        n = db.execute('SELECT count(*) FROM members').fetchone()[0]
        by_state = dict(db.execute('SELECT terminal_state,count(*) FROM members GROUP BY terminal_state'))
        if (n != counts['scanned'] or by_state != {s: counts[s] for s in STATES}
                or db.execute('SELECT count(DISTINCT cid) FROM members').fetchone()[0] != len(ids)):
            raise ValueError('queryable member database differs from full replay')
        for state in STATES:
            if sum(1 for _ in json_rows(out / LIST_FILES[state])) != counts[state]:
                raise ValueError('terminal state ID list differs')
    finally:
        db.close()
    report = json.loads((out / 'report.json').read_text())
    if (report['scanned'] != counts['scanned'] or report['by_terminal_state'] != {s: counts[s] for s in STATES}
            or report['by_purpose_yes'] != dict(purpose_counts) or report['formal_R1_qualified'] != 0
            or report['human_review_performed'] is not False or report['formal_R1_R4_completion'] is not False
            or report['topic_mask_reached_qualification_rows'] != topic_hits
            or report['source_decision_rows'] != rights_rows):
        raise ValueError('data foundation report differs from full replay')
    if topic_hits != len(topic) or topic_rows != len(topic):
        raise ValueError('immutable topic mask no longer reaches the qualification population')
    idx = json.loads((out / 'delivery-index.json').read_text())
    expected = {str(p.relative_to(root)) for p in out.rglob('*') if p.is_file()
                and p.name not in ('manifest.json', 'delivery-index.json')}
    if {r['path'] for r in idx['products']} != expected:
        raise ValueError('delivery index does not cover every product')
    return dict(status='ready', scanned=counts['scanned'], by_terminal_state={s: counts[s] for s in STATES},
                by_purpose_yes=dict(purpose_counts), distinct_chunk_ids=len(ids),
                topic_mask_reached_qualification_rows=topic_hits,
                formal_R1_qualified=0, human_review_performed=False, formal_R1_R4_completion=False)


def active(root):
    root = Path(root).resolve()
    ptr = json.loads((root / 'data/manifests' / POINTER).read_text())
    if ptr.get('schema_version') != SCHEMA:
        raise ValueError('unknown active data foundation pointer')
    verify_binding(root, ptr['manifest'])
    return ptr['manifest']


class Foundation:
    """Bounded-memory query/load API for the released per-purpose members."""
    def __init__(self, root, manifest_ref=None):
        self.root = Path(root).resolve()
        if manifest_ref is None:
            manifest_ref = active(self.root)
        verify_binding(self.root, manifest_ref)
        self.m = json.loads((self.root / manifest_ref['path']).read_text())
        if self.m.get('schema_version') != VERSION or self.m.get('formal_R1_granted') is not False:
            raise ValueError('unknown data foundation release')
        self.view = manifest_ref['sha256']
        self.base = (self.root / manifest_ref['path']).parent
        self.outputs = {r['path']: r for r in self.m['outputs']}
        for ref in self.outputs.values():
            verify_binding(self.root, ref)
        self.db = sqlite3.connect((self.base / MEMBERS_DB).as_uri() + '?mode=ro', uri=True)
        self.db.row_factory = sqlite3.Row
        self.report = json.loads((self.base / 'report.json').read_text())
        try:
            self.n = self.db.execute('SELECT count(*) FROM members').fetchone()[0]
            if self.n != self.report['scanned'] or self.n == 0:
                raise ValueError('actual foundation population differs')
        except BaseException:
            self.db.close(); raise

    def close(self):
        self.db.close()

    def summary(self):
        return dict(self.report, view=self.view, roles=self.products())

    def products(self):
        return {name: dict(file=file, bytes=self.outputs[str((self.base / file).relative_to(self.root))]['bytes'],
                           sha256=self.outputs[str((self.base / file).relative_to(self.root))]['sha256'])
                for name, file in ROLES.items()}

    def query(self, state='', family='', split='', cid='', purpose='', limit=10, after=0):
        if type(limit) is not int or not 1 <= limit <= 100 or type(after) is not int or after < 0:
            raise ValueError('invalid foundation page')
        if state and state not in STATES:
            raise ValueError('unknown terminal state')
        if purpose and purpose not in PURPOSES:
            raise ValueError('unknown purpose')
        clauses, args = [], []
        if cid:
            if not re.fullmatch('[0-9a-f]{64}', cid):
                raise ValueError('invalid chunk id')
            clauses.append('cid=?'); args.append(cid)
        for column, value in (('terminal_state', state), ('family', family), ('split', split)):
            if value:
                clauses.append(column + '=?'); args.append(value)
        if purpose:
            clauses.append("json_extract(purposes,?)=?"); args += ['$.' + purpose, 'yes']
        where = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
        total = self.db.execute('SELECT count(*) FROM members ' + where, args).fetchone()[0]
        found = self.db.execute('SELECT payload FROM members ' + where + ' ORDER BY cid LIMIT ? OFFSET ?',
                                tuple(args) + (limit, after)).fetchall()
        return dict(view=self.view, total=total, items=[json.loads(r[0]) for r in found],
                    next_cursor=after + limit if total > after + limit else None)

    def detail(self, cid):
        return self.query(cid=cid, limit=1)

    def export(self, role):
        if role not in ROLES:
            raise ValueError('unknown foundation export role')
        rel = str((self.base / ROLES[role]).relative_to(self.root))
        verify_binding(self.root, self.outputs[rel])
        return self.base / ROLES[role]

    def batches(self, batch_size=64):
        if type(batch_size) is not int or not 1 <= batch_size <= 256:
            raise ValueError('invalid foundation batch size')
        batch = []; count = 0
        for line in json_rows(self.export('members')):
            batch.append(line); count += 1
            if len(batch) == batch_size:
                yield batch; batch = []
        if batch:
            yield batch
        if count != self.n:
            raise ValueError('complete foundation export count differs')


def activate(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    result = verify(root, path)
    atomic_json(root / 'data/manifests' / POINTER,
                dict(schema_version=SCHEMA, manifest=binding(root, path), verified=result))
    return result
