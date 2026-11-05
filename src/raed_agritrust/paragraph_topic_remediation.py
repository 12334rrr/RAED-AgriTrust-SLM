"""Immutable topic-remediated paragraph CPT release.

Starts from the frozen, fully verified open-license paragraph release, removes
only the ID-bound topic/subject quarantined members, and re-emits every real
consumer artifact (knowledge records, training JSONL, eligibility, rights,
sharded BM25 index, report, manifest). Old releases and their closures are
never modified; the underlying text of retained rows is byte-identical.
"""
import json
from pathlib import Path
import re
import shutil
import sqlite3

from . import paragraph_cpt as base
from . import paragraph_license_recovery as license_recovery
from . import topic_scope
from .acquisition import lease
from .auto_release.index_v2 import ShardedBM25Index
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, row_hash
from .data_pipeline.inventory import atomic_json
from .data_pipeline.store import Store
from .paragraph_data import ParagraphData
from .selection_view import json_rows, unpack

VERSION = 'agri-paragraph-topic-remediation-v1'
KEEP = ('recovery-decisions.jsonl', 'source-verification.json')
TOPIC_REASON = 'topic_subject_scope_quarantine'


def prepare(root, config):
    root = Path(root).resolve()
    cfg = json.loads(Path(config).read_text())
    if cfg.get('schema_version') != VERSION:
        raise ValueError('unknown paragraph topic remediation contract')
    for key in ('source_manifest', 'topic_manifest', 'base_config'):
        verify_binding(root, cfg[key])
    sm = json.loads((root / cfg['source_manifest']['path']).read_text())
    if sm.get('schema_version') != base.VERSION or sm.get('formal_R1_granted') is not False:
        raise ValueError('source paragraph release changed')
    for ref in sm['inputs'] + sm['outputs']:
        verify_binding(root, ref)
    tm = json.loads((root / cfg['topic_manifest']['path']).read_text())
    if tm.get('schema_version') != topic_scope.VERSION or tm.get('formal_R1_granted') is not False:
        raise ValueError('unknown topic scope inventory')
    tcfg = json.loads((root / tm['config']['path']).read_text())
    if tcfg['source_manifest'] != cfg['source_manifest']:
        raise ValueError('topic scope is not bound to this paragraph release')
    for ref in tm['outputs']:
        verify_binding(root, ref)
    base_cfg = json.loads((root / cfg['base_config']['path']).read_text())
    if base_cfg.get('schema_version') != base.VERSION:
        raise ValueError('original paragraph index configuration changed')
    return root, cfg, sm, tm, base_cfg


def flagged_rows(root, tm):
    out = (root / tm['outputs'][0]['path']).parent
    records = list(json_rows(out / topic_scope.FLAGGED))
    if sorted(d['chunk_id'] for d in records) != sorted(tm['quarantined_ids']) or len(records) != len(tm['quarantined_ids']):
        raise ValueError('topic quarantine ID list differs from exported decisions')
    return records, out


def _quarantine_decisions(db, by_parent):
    """Mark the exact paragraph slots as quarantine inside the frozen decision rows."""
    changed = 0
    for pkey, wanted in by_parent.items():
        got = db.execute('SELECT payload FROM decisions WHERE pkey=?', (pkey,)).fetchone()
        if got is None:
            raise ValueError('missing source eligibility for quarantined paragraph')
        decision = unpack(got[0])
        slots = {p.get('chunk_id'): p for p in decision.get('paragraphs', [])}
        for cid, reason in wanted.items():
            slot = slots.get(cid)
            if slot is None:
                raise ValueError('quarantined paragraph has no original eligibility slot')
            if slot.get('status') != 'accepted_auto':
                raise ValueError('quarantined paragraph was not an accepted slot')
            slot.update(status='quarantine', reasons=sorted(set(slot.get('reasons', []) + [TOPIC_REASON, reason])),
                        topic_scope_version=VERSION)
            changed += 1
        db.execute('UPDATE decisions SET payload=? WHERE pkey=?', (Store.pack(decision), pkey))
    return changed


def build(root, config, run_id):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid topic remediation run id')
    root = Path(root).resolve()
    with lease(root / 'data/interim' / run_id / '_worker.lock'):
        root, cfg, sm, tm, base_cfg = prepare(root, config)
        flags, tbase = flagged_rows(root, tm)
        source_ref = cfg['source_manifest']
        source_base = (root / source_ref['path']).parent
        out = root / 'data/processed/paragraph-cpt' / run_id
        if (out / 'manifest.json').exists():
            raise ValueError('immutable topic remediation release exists')
        out.mkdir(parents=True, exist_ok=True)
        for name in KEEP:
            shutil.copy2(source_base / name, out / name)
        path = out / 'corpus.sqlite'
        src = sqlite3.connect((source_base / 'corpus.sqlite').as_uri() + '?mode=ro', uri=True)
        db = sqlite3.connect(path)
        src.backup(db)
        src.close()
        try:
            ids = {d['chunk_id'] for d in flags}
            by_parent = {}
            for cid, pkey in db.execute('SELECT cid,pkey FROM rows'):
                if cid in ids:
                    by_parent.setdefault(pkey, {})[cid] = next(f['reasons'][0] for f in flags if f['chunk_id'] == cid)
            if len(by_parent) == 0 or sum(len(v) for v in by_parent.values()) != len(ids):
                raise ValueError('topic quarantine IDs do not map to real source rows')
            original = db.execute('SELECT count(*) FROM rows').fetchone()[0]
            changed = _quarantine_decisions(db, by_parent)
            if changed != len(ids):
                raise ValueError('eligibility replay changed an unexpected number of slots')
            db.execute('DELETE FROM rows WHERE cid IN (%s)' % ','.join('?' * len(ids)), tuple(ids))
            remaining = db.execute('SELECT count(*) FROM rows').fetchone()[0]
            if remaining != original - len(ids) or not remaining:
                raise ValueError('unexpected topic remediation membership')
            for ref in (source_ref, cfg['topic_manifest'], binding(root, Path(config).resolve()),
                        binding(root, Path(__file__).resolve()), binding(root, Path(topic_scope.__file__))):
                db.execute('INSERT OR IGNORE INTO bindings VALUES(?,?)', (ref['path'], json.dumps(ref, sort_keys=True)))
            db.commit()
            base.export_files(root, out, db, base_cfg)
            old_report = json.loads((source_base / 'report.json').read_text())
            reasons = dict(old_report.get('reasons', {}))
            reasons[TOPIC_REASON] = len(ids)
            topic_report = json.loads((tbase / 'report.json').read_text())
            report = dict(old_report, knowledge=remaining, cpt_train=remaining,
                          documents=db.execute('SELECT count(DISTINCT pkey) FROM rows').fetchone()[0],
                          reasons=reasons, run_id=run_id,
                          topic_scope=dict(version=VERSION, topic_manifest=cfg['topic_manifest'],
                                           quarantined=len(ids), retained=remaining,
                                           original=original,
                                           scanned=topic_report['scanned'],
                                           retained_with_ambiguity=topic_report['retained_with_ambiguity'],
                                           retained_counterexamples=topic_report['retained_counterexamples'],
                                           propagation=topic_report['propagation'],
                                           review=topic_report['review'],
                                           notice='按原件证据的结构主题范围整改；被隔离成员按ID与来源族冻结，后续子集变化不会自动复活。不是专家审核或R1–R4验收。'),
                          notice=old_report['notice'] + ' 本版另按主题范围规则隔离上述研究主体不符来源。')
            dump(out / 'report.json', report)
            with (out / 'topic-quarantined.jsonl').open('x', encoding='utf-8') as f:
                for d in flags:
                    f.write(json.dumps(d, ensure_ascii=False, sort_keys=True) + '\n')
            dump(out / 'topic-scope.json', dict(version=VERSION, topic_manifest=cfg['topic_manifest'],
                 source_release=source_ref, quarantined_ids=sorted(ids), quarantined=len(ids),
                 original=original, retained=remaining))
            db.close(); db = None
            refs = list({r['path']: r for r in sm['inputs'] + sm['outputs'] + tm['outputs'] +
                         [source_ref, cfg['topic_manifest'], cfg['base_config'],
                          binding(root, Path(config).resolve()), binding(root, Path(__file__).resolve()),
                          binding(root, Path(topic_scope.__file__))]}.values())
            for ref in refs:
                verify_binding(root, ref)
            dump(out / 'manifest.json', dict(schema_version=base.VERSION, run_id=run_id, inputs=refs,
                 config=binding(root, Path(config).resolve()), report=binding(root, out / 'report.json'),
                 outputs=[binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()],
                 accepted_purposes=['local_train', 'index'], formal_R1_granted=False,
                 license_recovery=sm['license_recovery'],
                 topic_scope=dict(version=VERSION, source_release=source_ref,
                                  topic_manifest=cfg['topic_manifest'], quarantined_ids=sorted(ids))))
            return out / 'manifest.json'
        finally:
            if db is not None:
                db.close()


def verify_release(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    m = json.loads(path.read_text())
    if (m.get('schema_version') != base.VERSION or m.get('formal_R1_granted') is not False
            or m.get('topic_scope', {}).get('version') != VERSION):
        raise ValueError('unknown topic remediated paragraph release')
    out = path.parent
    for ref in m['inputs'] + m['outputs']:
        verify_binding(root, ref)
    if {r['path'] for r in m['outputs']} != {str(p.relative_to(root)) for p in out.rglob('*') if p.is_file() and p != path}:
        raise ValueError('unbound topic remediation output')
    cfg = json.loads((root / m['config']['path']).read_text())
    _, cfg, sm, tm, base_cfg = prepare(root, root / m['config']['path'])
    if cfg['source_manifest'] != m['topic_scope']['source_release'] or cfg['topic_manifest'] != m['topic_scope']['topic_manifest']:
        raise ValueError('topic remediation source binding differs')
    topic_result = topic_scope.verify(root, root / cfg['topic_manifest']['path'])
    flags, tbase = flagged_rows(root, tm)
    ids = {d['chunk_id'] for d in flags}
    if set(m['topic_scope']['quarantined_ids']) != ids:
        raise ValueError('immutable quarantine IDs differ')
    source_base = (root / cfg['source_manifest']['path']).parent
    source_records = source_base / 'records.jsonl'
    expected = []
    for row in json_rows(source_records):
        if row['chunk_id'] in ids:
            continue
        expected.append(row)
    db = sqlite3.connect((out / 'corpus.sqlite').as_uri() + '?mode=ro', uri=True)
    try:
        actual = [unpack(p) for p, in db.execute('SELECT payload FROM rows ORDER BY ordinal')]
        if actual != expected:
            raise ValueError('retained paragraph rows differ from frozen source minus quarantine')
        if db.execute('SELECT count(*) FROM rows WHERE cid IN (%s)' % ','.join('?' * len(ids)), tuple(ids)).fetchone()[0]:
            raise ValueError('quarantined member revived')
        source_db = sqlite3.connect((source_base / 'corpus.sqlite').as_uri() + '?mode=ro', uri=True)
        try:
            cid_pkey = {cid: pkey for cid, pkey in source_db.execute('SELECT cid,pkey FROM rows')}
        finally:
            source_db.close()
        by_parent = {}
        for d in flags:
            if d['chunk_id'] not in cid_pkey:
                raise ValueError('quarantined ID missing from frozen source corpus')
            by_parent.setdefault(cid_pkey[d['chunk_id']], set()).add(d['chunk_id'])
        for pkey, cids in by_parent.items():
            got = db.execute('SELECT payload FROM decisions WHERE pkey=?', (pkey,)).fetchone()
            if got is None:
                raise ValueError('missing eligibility')
            slots = {p.get('chunk_id'): p for p in unpack(got[0]).get('paragraphs', [])}
            for cid in cids:
                if slots.get(cid, {}).get('status') != 'quarantine' or TOPIC_REASON not in slots.get(cid, {}).get('reasons', []):
                    raise ValueError('quarantine eligibility not recorded')
    finally:
        db.close()
    if list(json_rows(out / 'records.jsonl')) != expected:
        raise ValueError('knowledge export differs')
    train = iter(json_rows(out / 'cpt-train.jsonl'))
    for row in expected:
        sample = next(train, None)
        if (sample is None or sample['row_sha256'] != row_hash(sample) or sample['sample_id'] != row['chunk_id']
                or sample['text'] != row['text'] or sample['split'] != 'train'
                or sample['source_attribution'] != row['source_attribution']
                or sample['rights_decision_id'] != row['rights_decision_id']
                or sample['teacher_distillation'] is not False or sample['human_review_performed'] is not False):
            raise ValueError('continued-pretraining export differs')
    if next(train, None) is not None:
        raise ValueError('extra training export')
    idx = ShardedBM25Index(out / 'index')
    try:
        indexed = [cid for con in idx._connections() for cid, in con.execute('SELECT chunk_id FROM docs')]
    finally:
        idx.close()
    want = {r['chunk_id'] for r in expected}
    if len(indexed) != len(want) or set(indexed) != want:
        raise ValueError('physical index membership differs from retained paragraphs')
    report = json.loads((out / 'report.json').read_text())
    if (report['knowledge'] != len(expected) or report['cpt_train'] != len(expected)
            or report['topic_scope']['quarantined'] != len(ids) or report['topic_scope']['original'] != len(expected) + len(ids)
            or report['human_review_performed'] is not False or report['formal_R1_R4_completion'] is not False
            or report['expert_verified'] != 0 or report['teacher_distillation'] != 0):
        raise ValueError('topic remediation report differs')
    consumer = ParagraphData(root, binding(root, path))
    try:
        n = consumer.n
        if n != len(expected):
            raise ValueError('generic paragraph consumer sees a different population')
    finally:
        consumer.close()
    return dict(status='ready', knowledge=len(expected), cpt_train=len(expected),
                documents=report['documents'], quarantined=len(ids), original=len(expected) + len(ids),
                actual_index_members=len(indexed), topic_scan=topic_result['scanned'],
                propagation=report['topic_scope']['propagation'],
                full_source_replay='frozen source bindings + full row-level replay',
                model_training_performed=False, human_review_performed=False,
                expert_verified=0, teacher_distillation=0, formal_R1_R4_completion=False)


def activate(root, manifest):
    root = Path(root).resolve()
    path = Path(manifest).resolve()
    result = verify_release(root, path)
    atomic_json(root / 'data/manifests/active-paragraph-cpt.json',
                dict(schema_version='active-paragraph-cpt-v1', manifest=binding(root, path)))
    return result
