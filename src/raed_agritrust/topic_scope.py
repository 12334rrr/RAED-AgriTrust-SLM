"""Original-evidence-backed topic/subject scope remediation.

Scans the *actual* released paragraph CPT corpus end to end, applies explicit
subject rules with declared counterexamples, and emits an immutable decision
set. It also resolves the same quarantined original XML sources against the
frozen unified candidate view so the mask is applied *before* BM25 statistics,
scoring, pagination and parent-context merging. Nothing is rewritten:
quarantined rows are removed by ID, retained ambiguities are recorded verbatim,
and no expert/factual claim is manufactured. This is a structural rule
surface, not a semantic-recall proof or R1-R4 acceptance.
"""
from collections import Counter
import json
from pathlib import Path
import re
import sqlite3

from .acquisition import lease
from .auto_release.canonical_audit import field_signature
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest
from .data_pipeline.inventory import atomic_json
from .selection_view import json_rows, verify

VERSION = 'agri-topic-scope-v1'
POINTER = 'active-topic-scope.json'
SCHEMA = 'active-topic-scope-v1'
DECISIONS = 'cpt-decisions.jsonl'
FLAGGED = 'flagged.jsonl'
AMBIGUITY = 'retained-ambiguity.jsonl'
FLAGS_DB = 'flags.sqlite'
CANDIDATE_DB = 'candidate-flags.sqlite'
CANDIDATE_ROWS = 'candidate-flagged.jsonl'
CONSOLIDATED_POINTER = 'active-consolidated-index.json'


def load(root, config):
    root = Path(root).resolve()
    cfg = json.loads(Path(config).read_text())
    if cfg.get('schema_version') != VERSION:
        raise ValueError('unknown topic scope contract')
    for key in ('source_manifest', 'probe_evidence'):
        verify_binding(root, cfg[key])
    sm = json.loads((root / cfg['source_manifest']['path']).read_text())
    if sm.get('schema_version') != 'agri-paragraph-cpt-v1' or sm.get('formal_R1_granted') is not False:
        raise ValueError('topic scope requires the frozen released paragraph corpus')
    for ref in sm['outputs']:
        verify_binding(root, ref)
    records = next(r['path'] for r in sm['outputs'] if r['path'].endswith('/records.jsonl'))
    compiled = {
        'allow': [(x['id'], re.compile(x['pattern'], re.I), x['reason']) for x in cfg['title_allowlist']],
        'exclude': [(x['id'], re.compile(x['pattern'], re.I), x['reason']) for x in cfg['title_exclusions']],
        'retain': [(x['id'], re.compile(x['pattern'], re.I), x['reason']) for x in cfg['paragraph_retain_rules']],
        'terms': [re.compile(r'\b' + re.escape(t) + r'\b', re.I) for t in cfg['clinical_probe_terms']],
    }
    return root, cfg, sm, root / records, compiled


def _surface(text, patterns):
    for pat in patterns:
        m = pat.search(text)
        if m:
            return dict(term=m.group(0), start=m.start(), end=m.end(),
                        quote=text[max(0, m.start() - 90):min(len(text), m.end() + 110)])
    return None


def decide(row, compiled, cfg):
    title = row['source_attribution']['title']
    text = row['text']
    base = dict(chunk_id=row['chunk_id'], source_family=row['source_family'], doc_id=row['doc_id'],
                title=title, text_sha256=row['text_sha256'], source_hash=row['source_hash'],
                char_start=row['char_start'], char_end=row['char_end'],
                coordinate_system=row['position']['coordinate_system'], xpath=row['position']['xpath'],
                source_path=row['upstream_locator']['path'], row_sha256=digest(row),
                rule_version=VERSION, method=cfg['review']['decision_method'],
                human_review_performed=False, expert_verified=False)
    allowed = [rid for rid, pat, _ in compiled['allow'] if pat.search(title)]
    if allowed:
        return dict(base, status='retained_counterexample', reasons=[], rule_id='allowlist:' + allowed[0],
                    evidence=[dict(kind='title_allowlist', rule_id=allowed[0], quote=title)],
                    note='Explicit reviewed counterexample; title keyword alone is not a quarantine ground.')
    excluded = [rid for rid, pat, _ in compiled['exclude'] if pat.search(title)]
    if excluded:
        reason = next(r for rid, _, r in compiled['exclude'] if rid == excluded[0])
        return dict(base, status='quarantine', reasons=[reason], rule_id='title_exclusion:' + excluded[0],
                    evidence=[dict(kind='original_title', rule_id=excluded[0], quote=title)],
                    note='Whole-source subject scope; every released paragraph of this source is quarantined.')
    hit = _surface(text, compiled['terms'])
    if hit is None:
        return dict(base, status='accepted_auto', reasons=[], rule_id=None, evidence=[],
                    note='No declared clinical-term probe hit; not an independent topic-quality certification.')
    retained = [rid for rid, pat, _ in compiled['retain'] if pat.search(text)]
    rid = 'paragraph_retain:' + retained[0] if retained else 'paragraph_retain:background_clinical_mention'
    return dict(base, status='retained_flagged', reasons=[], rule_id=rid,
                evidence=[dict(kind='original_span', term=hit['term'], start=hit['start'], end=hit['end'],
                               quote=hit['quote'], coordinate_system=row['position']['coordinate_system'])],
                note='Clinical term retained as background/affiliation/ethics/original-wording ambiguity; source text unchanged.')


def scan(records_path, compiled, cfg):
    """Stream the whole corpus; bounded memory, one decision per real row."""
    for row in json_rows(records_path):
        yield decide(row, compiled, cfg)


def consolidated(root):
    """Resolve the frozen unified candidate membership and its physical corpora."""
    root = Path(root).resolve()
    pointer = root / 'data/manifests' / CONSOLIDATED_POINTER
    ptr = json.loads(pointer.read_text())
    if ptr.get('schema_version') != 'active-consolidated-index-v1':
        raise ValueError('unknown consolidated index pointer')
    consumption_path = root / ptr['consumption_path']
    consumption = json.loads(consumption_path.read_text())
    if consumption.get('output_id') != ptr['run_id']:
        raise ValueError('consolidated consumption does not match active pointer')
    selection_path = root / 'data/processed/acquisition-release' / consumption['output_id'] / 'selection.sqlite'
    sel = binding(root, selection_path)
    if sel['sha256'] != consumption['selection_sha256']:
        raise ValueError('frozen selected membership changed')
    return [binding(root, pointer), binding(root, consumption_path), sel], consumption, selection_path


def candidate_members(root, source_paths, consumption, selection_path, refs):
    """Locate *actual* selected members of the quarantined original XML files.

    Streams each physical corpus once with a bounded byte-string probe, then
    resolves each hit against the frozen selected membership and verifies the
    exact frozen field signature of the original row. No source text is edited.
    """
    root = Path(root).resolve()
    names = {Path(p).name.encode() for p in source_paths}
    wanted = {}
    probes = 0
    for origin, spec in enumerate(consumption['index_sources']):
        corpus = root / spec['corpus_path']
        if not corpus.is_file():
            raise ValueError('physical candidate corpus missing: ' + spec['corpus_path'])
        refs.append(dict(path=spec['corpus_path'], sha256=consumption['index_sources'][origin].get('corpus_sha256'),
                         declared_by='active-consolidated-index/consumption.json', origin=origin))
        with corpus.open('rb') as f:
            for line in f:
                probes += 1
                if not any(n in line for n in names):
                    continue
                row = json.loads(line)
                path = row.get('upstream_locator', {}).get('path')
                if path in source_paths:
                    wanted[row['chunk_id']] = (origin, path, row)
    db = sqlite3.connect(selection_path.as_uri() + '?mode=ro', uri=True)
    try:
        result = []
        for cid, (origin, path, row) in sorted(wanted.items()):
            got = db.execute('SELECT pkey,row_sha,origin,cohort FROM selected WHERE cid=?', (cid,)).fetchone()
            if got is None:
                continue
            pkey, row_sha, real_origin, cohort = got
            if real_origin != origin or field_signature(row) != row_sha:
                raise ValueError('candidate original row or membership differs from frozen selection')
            result.append(dict(chunk_id=cid, pkey=pkey, row_sha=row_sha, origin=origin, cohort=cohort,
                               source_path=path, reason='topic_subject_scope_quarantine',
                               selection_sha256=consumption['selection_sha256']))
    finally:
        db.close()
    return result, probes


def apply_candidate_mask(view, manifest_ref, review=False):
    """Mask before scoring/context; preserve every frozen historical producer."""
    root = view.root
    verify_binding(root, manifest_ref)
    m = json.loads(verify(root, manifest_ref).read_text())
    if m.get('schema_version') != VERSION or m.get('formal_R1_granted') is not False:
        raise ValueError('topic mask not bound to the topic scope release')
    ref = next(r for r in m['outputs'] if r['path'].endswith('/' + CANDIDATE_DB))
    dbpath = verify(root, ref)
    view.db.execute('ATTACH DATABASE ? AS topicscopedb', (dbpath.as_uri() + '?mode=ro',))
    attached = {row[1] for row in view.db.execute('PRAGMA database_list')}
    source_table = 'frozen.selected' if 'frozen' in attached else 'main.selected'
    if view.db.execute('SELECT count(*) FROM topicscopedb.flags f WHERE NOT EXISTS('
                       'SELECT 1 FROM ' + source_table + ' s WHERE s.cid=f.cid AND s.pkey=f.pkey AND s.row_sha=f.row_sha)').fetchone()[0]:
        raise ValueError('foreign topic flagged members')
    view.db.execute('PRAGMA query_only=OFF')
    sql = view.db.execute("SELECT sql FROM sqlite_temp_master WHERE type='view' AND name='selected'").fetchone()
    if sql is None:
        raise ValueError('candidate view has no maskable selected view')
    view.db.execute('CREATE TEMP VIEW pre_topic_selected AS ' + re.split(r'\bAS\b', sql[0], maxsplit=1, flags=re.I)[1])
    view.db.execute('DROP VIEW selected')
    view.db.execute('CREATE TEMP VIEW selected AS SELECT s.* FROM pre_topic_selected s WHERE '
                    + ('' if review else 'NOT ') + 'EXISTS(SELECT 1 FROM topicscopedb.flags f WHERE f.cid=s.cid)')
    view.db.execute('PRAGMA query_only=ON')
    view.allowed = {}
    view.n, view.total_length = view.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone()
    view.topic_manifest = manifest_ref
    return view


def check_propagation(root, cfg, flagged_path):
    """Real membership checks against the two other released usable datasets."""
    root = Path(root).resolve()
    flagged = list(json_rows(flagged_path))
    families = {d['source_family'] for d in flagged}
    ids = {d['chunk_id'] for d in flagged}
    titles = {d['title'] for d in flagged}
    checks = {}
    for name, pointer in (('definition_sft', 'active-source-bound-training.json'),
                          ('reference_library', 'active-reference-library.json')):
        ptr = json.loads((root / 'data/manifests' / pointer).read_text())
        ref = ptr['manifest']
        verify_binding(root, ref)
        m = json.loads((root / ref['path']).read_text())
        base = (root / ref['path']).parent
        role = 'evidence-qa-train.jsonl' if name == 'definition_sft' else 'records.jsonl'
        p = next((base / r['path'].split('/')[-1] for r in m['outputs'] if r['path'].endswith('/' + role)), None)
        scanned = 0; by_id = 0; by_family = 0; by_title = 0
        if p is not None and p.exists():
            for row in json_rows(p):
                scanned += 1
                rid = row.get('sample_id') or row.get('chunk_id')
                if rid in ids:
                    by_id += 1
                if row.get('source_family') in families:
                    by_family += 1
                t = (row.get('source_attribution') or {}).get('title')
                if t in titles:
                    by_title += 1
        checks[name] = dict(manifest=ref['path'], scanned=scanned, quarantined_chunk_id_hits=by_id,
                            quarantined_source_family_hits=by_family, quarantined_title_hits=by_title,
                            requires_new_release=bool(by_id or by_family or by_title),
                            status='affected' if (by_id or by_family or by_title) else 'no_member_overlap')
    return dict(schema_version=VERSION, summary={k: v['status'] for k, v in checks.items()},
                checks=checks, quarantined_source_families=len(families), quarantined_ids=len(ids),
                note='Actual member-level overlap check against the two other active usable releases; a no-overlap result is a measurement, not an assumption.')


def build(root, config, run_id):
    root = Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid topic scope run id')
    with lease(root / 'data/interim' / run_id / '_worker.lock'):
        root, cfg, sm, records, compiled = load(root, config)
        out = root / 'data/processed/topic-scope' / run_id
        if (out / 'manifest.json').exists():
            raise ValueError('immutable topic scope release exists')
        out.mkdir(parents=True, exist_ok=True)
        counts = Counter()
        rules = Counter()
        db = sqlite3.connect(out / FLAGS_DB)
        db.execute('CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey TEXT,row_sha TEXT,reasons TEXT,evidence TEXT,source_family TEXT,title TEXT)')
        try:
            with (out / DECISIONS).open('x', encoding='utf-8') as allf, \
                 (out / FLAGGED).open('x', encoding='utf-8') as flagf, \
                 (out / AMBIGUITY).open('x', encoding='utf-8') as amb:
                for d in scan(records, compiled, cfg):
                    line = json.dumps(d, ensure_ascii=False, sort_keys=True) + '\n'
                    allf.write(line)
                    counts['scanned'] += 1
                    counts[d['status']] += 1
                    rules[d['rule_id'] or 'no_rule'] += 1
                    if d['status'] == 'quarantine':
                        flagf.write(line)
                        db.execute('INSERT INTO flags VALUES(?,?,?,?,?,?,?)',
                                   (d['chunk_id'], d['doc_id'], d['row_sha256'], json.dumps(d['reasons']),
                                    json.dumps(d['evidence'], ensure_ascii=False), d['source_family'], d['title']))
                    elif d['status'] in ('retained_flagged', 'retained_counterexample'):
                        amb.write(line)
            db.commit()
            if not counts['quarantine'] or not counts['scanned']:
                raise ValueError('refusing empty or no-op topic scope release')
            propagation = check_propagation(root, cfg, out / FLAGGED)
            dump(out / 'propagation.json', propagation)
            source_paths = {d['source_path'] for d in json_rows(out / FLAGGED)}
            refs, consumption, selection_path = consolidated(root)
            members, probes = candidate_members(root, source_paths, consumption, selection_path, refs)
            cdb = sqlite3.connect(out / CANDIDATE_DB)
            cdb.execute('CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey TEXT,row_sha TEXT,origin INTEGER,cohort TEXT,source_path TEXT,reason TEXT)')
            cdb.executemany('INSERT INTO flags VALUES(?,?,?,?,?,?,?)',
                            [(x['chunk_id'], x['pkey'], x['row_sha'], x['origin'], x['cohort'], x['source_path'], x['reason']) for x in members])
            cdb.commit(); cdb.close()
            with (out / CANDIDATE_ROWS).open('x', encoding='utf-8') as f:
                for x in members:
                    f.write(json.dumps(x, ensure_ascii=False, sort_keys=True) + '\n')
            report = dict(schema_version=VERSION, run_id=run_id, status='ready',
                          source_manifest=cfg['source_manifest'], probe_evidence=cfg['probe_evidence'],
                          scanned=counts['scanned'], by_status={k: v for k, v in counts.items() if k != 'scanned'},
                          by_rule=dict(rules), quarantined=counts['quarantine'],
                          retained_with_ambiguity=counts['retained_flagged'],
                          retained_counterexamples=counts['retained_counterexample'],
                          candidate_view=dict(output_id=consumption['output_id'],
                                              selection_sha256=consumption['selection_sha256'],
                                              candidate_rows_probed=probes,
                                              quarantined_source_files=len(source_paths),
                                              quarantined_candidate_members=len(members),
                                              mask_stage='before BM25 N/DF, scoring, pagination, detail and parent-context merge'),
                          review=cfg['review'], propagation=propagation['summary'],
                          formal_R1_R4_completion=False, teacher_distillation=0,
                          human_review_performed=False, expert_verified=0,
                          notice='结构主题范围规则整改；不是领域专家审核、农业事实认证或R1–R4验收。')
            dump(out / 'report.json', report)
            declared = [r for r in refs if r.get('declared_by')]
            hard = [r for r in refs if not r.get('declared_by')]
            allrefs = [cfg['source_manifest'], cfg['probe_evidence'], binding(root, Path(config).resolve()),
                       binding(root, Path(__file__).resolve())] + sm['outputs'] + hard
            allrefs = list({r['path']: r for r in allrefs}.values())
            for ref in allrefs:
                verify_binding(root, ref)
            db.close(); db = None
            dump(out / 'manifest.json', dict(schema_version=VERSION, run_id=run_id,
                 config=binding(root, Path(config).resolve()), inputs=allrefs,
                 outputs=[binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()],
                 report=binding(root, out / 'report.json'), formal_R1_granted=False,
                 declared_corpus_bindings=declared,
                 quarantined_ids=sorted(d['chunk_id'] for d in json_rows(out / FLAGGED))))
            return out / 'manifest.json'
        finally:
            if db is not None:
                db.close()


def verify(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    m = json.loads(path.read_text())
    if m.get('schema_version') != VERSION or m.get('formal_R1_granted') is not False:
        raise ValueError('unknown topic scope release')
    out = path.parent
    for ref in m['inputs'] + m['outputs']:
        verify_binding(root, ref)
    if {r['path'] for r in m['outputs']} != {str(p.relative_to(root)) for p in out.rglob('*') if p.is_file() and p != path}:
        raise ValueError('unbound topic scope output')
    cfg = json.loads((root / m['config']['path']).read_text())
    if cfg.get('schema_version') != VERSION:
        raise ValueError('topic scope config changed')
    _, _, _, records, compiled = load(root, root / m['config']['path'])
    expected = scan(records, compiled, cfg)
    got = json_rows(out / DECISIONS)
    flagged = list(json_rows(out / FLAGGED))
    ambiguity = list(json_rows(out / AMBIGUITY))
    n = 0; counts = Counter(); rules = Counter()
    for want in expected:
        have = next(got, None)
        if have != want:
            raise ValueError('topic decision replay differs')
        n += 1; counts[want['status']] += 1; rules[want['rule_id'] or 'no_rule'] += 1
        if want['status'] == 'quarantine':
            if next((x for x in flagged if x['chunk_id'] == want['chunk_id']), None) != want:
                raise ValueError('quarantine export differs')
        elif want['status'] in ('retained_flagged', 'retained_counterexample'):
            if next((x for x in ambiguity if x['chunk_id'] == want['chunk_id']), None) != want:
                raise ValueError('retained ambiguity export differs')
    if next(got, None) is not None:
        raise ValueError('extra topic decisions')
    if len(flagged) != counts['quarantine'] or len(ambiguity) != counts['retained_flagged'] + counts['retained_counterexample']:
        raise ValueError('topic decision split differs')
    db = sqlite3.connect((out / FLAGS_DB).as_uri() + '?mode=ro', uri=True)
    try:
        stored = [dict(cid=c, pkey=p, row_sha=s, reasons=json.loads(r), evidence=json.loads(e), source_family=f, title=t)
                  for c, p, s, r, e, f, t in db.execute('SELECT * FROM flags ORDER BY cid')]
    finally:
        db.close()
    want = [dict(cid=d['chunk_id'], pkey=d['doc_id'], row_sha=d['row_sha256'], reasons=d['reasons'],
                 evidence=d['evidence'], source_family=d['source_family'], title=d['title'])
            for d in sorted(flagged, key=lambda x: x['chunk_id'])]
    if stored != want or sorted(m['quarantined_ids']) != sorted(d['chunk_id'] for d in flagged):
        raise ValueError('topic flags or immutable quarantine ID list differs')
    source_paths = {d['source_path'] for d in flagged}
    refs, consumption, selection_path = consolidated(root)
    members, probes = candidate_members(root, source_paths, consumption, selection_path, refs)
    cdb = sqlite3.connect((out / CANDIDATE_DB).as_uri() + '?mode=ro', uri=True)
    try:
        actual = [dict(chunk_id=c, pkey=p, row_sha=s, origin=o, cohort=co, source_path=sp, reason=r)
                  for c, p, s, o, co, sp, r in cdb.execute('SELECT * FROM flags ORDER BY cid')]
    finally:
        cdb.close()
    columns = ('chunk_id', 'pkey', 'row_sha', 'origin', 'cohort', 'source_path', 'reason')
    if ([{k: x[k] for k in columns} for x in actual]
            != [{k: x[k] for k in columns} for x in sorted(members, key=lambda x: x['chunk_id'])]
            or list(json_rows(out / CANDIDATE_ROWS)) != members):
        raise ValueError('candidate mask membership replay differs')
    if [r['path'] for r in m.get('declared_corpus_bindings', [])] != [r['path'] for r in refs if r.get('declared_by')]:
        raise ValueError('declared physical corpus binding changed')
    report = json.loads((out / 'report.json').read_text())
    if (report['scanned'] != n or report['quarantined'] != counts['quarantine']
            or report['by_status'] != {k: v for k, v in counts.items() if k != 'scanned'}
            or report['by_rule'] != dict(rules) or report['candidate_view']['candidate_rows_probed'] != probes
            or report['candidate_view']['quarantined_candidate_members'] != len(members)
            or report['human_review_performed'] is not False or report['expert_verified'] != 0
            or report['formal_R1_R4_completion'] is not False):
        raise ValueError('topic scope report differs from full replay')
    prop = json.loads((out / 'propagation.json').read_text())
    if prop['summary'] != report['propagation']:
        raise ValueError('propagation report mismatch')
    return dict(status='ready', scanned=n, quarantined=counts['quarantine'],
                retained_with_ambiguity=counts['retained_flagged'],
                retained_counterexamples=counts['retained_counterexample'],
                candidate_rows_probed=probes, quarantined_candidate_members=len(members),
                propagation=report['propagation'], formal_R1_R4_completion=False,
                human_review_performed=False, expert_verified=0)


def active(root):
    root = Path(root).resolve()
    ptr = json.loads((root / 'data/manifests' / POINTER).read_text())
    if ptr.get('schema_version') != SCHEMA:
        raise ValueError('unknown active topic scope pointer')
    verify_binding(root, ptr['manifest'])
    return ptr['manifest']


def activate(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    result = verify(root, path)
    atomic_json(root / 'data/manifests' / POINTER,
                dict(schema_version=SCHEMA, manifest=binding(root, path), verified=result))
    return result
