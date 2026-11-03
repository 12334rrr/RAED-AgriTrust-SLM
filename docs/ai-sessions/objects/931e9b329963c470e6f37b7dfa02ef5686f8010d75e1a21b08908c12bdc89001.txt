"""Local, fail-closed remediation ledger; never promotes heuristic evidence to R1."""
from __future__ import annotations
import hashlib
import heapq
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from . import field_layer, selection_view
from .data_pipeline.contract import digest, file_hash
from .data_pipeline.quality import RISK

VERSION = 'data-completion-ledger-v1'


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')


def binding(root, path):
    root = Path(root).resolve()
    p = Path(path).resolve()
    if not p.is_relative_to(root):
        raise ValueError('evidence outside controlled root')
    before = p.stat()
    sha = file_hash(p)
    after = p.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('input changed while hashing')
    return dict(path=str(p.relative_to(root)), sha256=sha, bytes=after.st_size, mtime_ns=after.st_mtime_ns)


def verify_binding(root, ref):
    got = binding(root, root/ref['path'])
    if any(got[k] != ref[k] for k in ('sha256', 'bytes', 'mtime_ns')):
        raise ValueError('frozen evidence changed: '+ref['path'])


def language_disposition(text, declared):
    """Scripts are evidence, never a language classifier or an expert gold label."""
    script = field_layer.detect_script(field_layer.normalise(text))
    conflict = field_layer.declared_script_conflict(declared, script)
    supported = field_layer.languages_supported(declared, script)
    return dict(declared=declared, script=script, conflict=conflict, supported=supported,
                resolved_language=None, status='pending_language_review' if conflict or not supported else 'inherited_uncalibrated',
                reason='script_does_not_identify_language' if conflict or not supported else 'declaration_not_independently_verified')


def review_verdict(item, reviews, roster, item_sha):
    """Roster is a controlled input, not proof that an AI is a real expert."""
    seen = set()
    for row in reviews:
        identity = row.get('reviewer')
        person = roster.get(identity, {})
        if identity in seen or person.get('role') != 'domain_expert' or not person.get('authorization_evidence'):
            raise ValueError('duplicate or unauthorized reviewer')
        seen.add(identity)
        if row.get('item_sha256') != item_sha or not row.get('reviewed_at') or not row.get('basis'):
            raise ValueError('review missing version, date or substantive basis')
        if row.get('decision') not in ('accept', 'revise', 'quarantine'):
            raise ValueError('invalid review decision')
    required = 2 if item.get('pesticide_safety') else 1
    return 'expert_verified' if len(seen) >= required and all(r['decision']=='accept' for r in reviews) else 'pending_expert_review'


def route_evidence(record, role, excluded_families):
    """v2 allows original test evidence only in the dedicated evaluation index."""
    if role not in ('train', 'production_index', 'evaluation_index'):
        raise ValueError('unknown destination')
    if record.get('artifact_kind') != 'independent_original_evidence':
        raise ValueError('test QA, answers, explanations and paraphrases excluded')
    if record.get('source_family') in excluded_families and role != 'evaluation_index':
        raise ValueError('frozen evaluation family excluded')
    if role == 'evaluation_index' and record.get('split') != 'test':
        raise ValueError('evaluation evidence requires frozen test split')
    if not record.get('index_rights_ref') or not record.get('quality_evidence_ref'):
        raise ValueError('missing purpose/quality evidence')
    return True


def build(root, run_id):
    root = Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid run id')
    out = root/'data/processed/data-completion'/run_id
    out.mkdir(parents=True, exist_ok=False)
    pointer_path = root/'data/manifests/active-consolidated-index.json'
    pointer = json.loads(pointer_path.read_text())
    mp = root/pointer['consumption_path']
    if file_hash(mp) != pointer['consumption_sha256']:
        raise ValueError('active manifest changed')
    manifest = json.loads(mp.read_text())
    audit = root/pointer['audit_path']
    if file_hash(audit) != pointer['audit_sha256']:
        raise ValueError('independent audit changed')
    refs = [binding(root, p) for p in (pointer_path, mp, audit, Path(__file__))]
    base = root/'data/processed/acquisition-release'/pointer['run_id']
    view = selection_view.View(root, manifest, base)
    print('physical dependencies verified; scanning membership', flush=True)
    refs.append(binding(root, base/'selection.sqlite'))
    dependency_refs = {}
    for obj in [manifest]+manifest['index_sources']:
        for ref in obj.get('dependencies', []):
            selection_view.verify(root, ref)
            dependency_refs[ref['path']] = binding(root, root/ref['path'])
    refs.extend(dependency_refs.values())
    # All 41 leaf corpus bindings, including leaves served through a physical union.
    for ref in manifest['inputs']:
        for r in (dict(path=ref['path'],sha256=ref['sha256']),dict(path=ref['consumption_path'],sha256=ref['consumption_sha256'])):
            selection_view.verify(root,r)
            if r['path'] not in dependency_refs:
                refs.append(binding(root,root/r['path']))
    parent_presence = [{**r, 'exists': (root/r['path']).is_file()} for r in manifest['parent_references'].values()]
    if not all(r['exists'] for r in parent_presence):
        raise ValueError('missing frozen parent')
    ep = root/'data/eval/r4-evalset-20261031-01/items.jsonl'
    items = [json.loads(s) for s in ep.read_text().splitlines()]
    if len({r['item_id'] for r in items}) != len(items):
        raise ValueError('duplicate evaluation IDs')
    refs.append(binding(root,ep))
    old = root/'docs/research/r4-evalset-20261031-01/r4-evalset.manifest.json'
    if digest(items) != json.loads(old.read_text())['items_sha256']:
        raise ValueError('legacy logical R4 hash differs')
    refs.append(binding(root,old))
    families = {i['source_family'] for i in items}
    context_ids = defaultdict(list)
    for i in items:
        context_ids[hashlib.sha256(i['context'].encode()).hexdigest()].append(i['item_id'])
    db = sqlite3.connect(out/'qualification.sqlite')
    db.executescript('''CREATE TABLE qualification(cid TEXT PRIMARY KEY,doc TEXT,family TEXT,split TEXT,cohort TEXT,language TEXT,risk INTEGER,text_sha TEXT,rights_ref TEXT,reason TEXT);
    CREATE INDEX family_split ON qualification(family,split);
    CREATE TABLE language_issues(cid TEXT PRIMARY KEY,payload TEXT);
    CREATE TABLE review_sample(cid TEXT PRIMARY KEY,stratum TEXT,score TEXT);
    ''')
    counts, language, quality, rights = Counter(), Counter(), Counter(), Counter()
    by_cohort = Counter()
    samples = defaultdict(list)
    backgrounds = {}
    physical_counts = {}
    for origin, index in view.indexes.items():
        # SQL membership comparison avoids a million-document Python set.
        physical_counts[str(origin)] = sum(c.execute('SELECT count(*) FROM docs').fetchone()[0] for c in index._connections())
    with (out/'language-review.jsonl').open('w') as lf:
        for ordinal, cid in view.db.execute('SELECT ordinal,cid FROM selected ORDER BY ordinal'):
            row = view.get(cid)
            text = row['text']
            sha = hashlib.sha256(text.encode()).hexdigest()
            if sha != row['text_sha256']:
                raise ValueError('chunk content hash differs')
            ld = language_disposition(text,row.get('language') or '')
            risk = bool(RISK.search(text))
            reasons = ['quality_calibration_pending','semantic_duplicate_recall_not_measured']
            if ld['conflict'] or not ld['supported']:
                reasons.append('language_review_pending')
                ld.update(chunk_id=cid,doc_version=row['doc_version'],parent_reference=row['context_metadata_provenance']['parent_reference'],
                          text_sha256=sha,source_family=row['source_family'],text=text)
                db.execute('INSERT INTO language_issues VALUES(?,?)',(cid,json.dumps(ld,ensure_ascii=False)))
                lf.write(json.dumps(ld,ensure_ascii=False)+'\n')
            if risk: reasons.append('safety_applicability_review_pending')
            if row['source_family'] in families: reasons.append('r4_family_excluded_from_training')
            if len(text.strip()) < 80: reasons.append('short_context_review')
            for reason in reasons: quality[reason] += 1
            db.execute('INSERT INTO qualification VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (cid,row['doc_id'],row['source_family'],row['split'],row['consolidation_source_run'],row.get('language'),int(risk),sha,row.get('rights_decision_ref'),json.dumps(reasons)))
            counts['engineering_chunks'] += 1
            counts['r4_family_members_in_engineering_index'] += int(row['source_family'] in families)
            counts['language_conflicts'] += int(ld['conflict'])
            counts['unsupported_language'] += int(not ld['supported'])
            language[row.get('language') or 'unknown'] += 1
            by_cohort[row['consolidation_source_run']] += 1
            rights[str(row.get('rights_decision_ref'))] += 1
            stratum = '|'.join((row['consolidation_source_run'],ld['script'],'safety' if risk else 'ordinary'))
            score = int(digest([VERSION,cid]),16)
            heap = samples[stratum]
            entry = (-score,cid)
            if len(heap)<20: heapq.heappush(heap,entry)
            elif entry>heap[0]: heapq.heapreplace(heap,entry)
            if sha in context_ids:
                for iid in context_ids[sha]: backgrounds[iid] = row
            if ordinal % 25000 == 0:
                db.commit()
                print('scanned',ordinal,flush=True)
    for stratum, heap in samples.items():
        for score,cid in heap: db.execute('INSERT INTO review_sample VALUES(?,?,?)',(cid,stratum,str(-score)))
    db.commit()
    cross = db.execute('SELECT count(*) FROM (SELECT family FROM qualification GROUP BY family HAVING count(DISTINCT split)>1)').fetchone()[0]
    counts['unique_documents'] = db.execute('SELECT count(DISTINCT doc) FROM qualification').fetchone()[0]
    counts['unique_families'] = db.execute('SELECT count(DISTINCT family) FROM qualification').fetchone()[0]
    counts['quality_review_sample'] = db.execute('SELECT count(*) FROM review_sample').fetchone()[0]
    with (out/'quality-review.jsonl').open('w') as f:
        for cid,stratum,score in db.execute('SELECT * FROM review_sample ORDER BY cid'):
            row=view.get(cid)
            f.write(json.dumps(dict(chunk=row,stratum=stratum,selection_score=score,decision=None,reviewer=None,reviewed_at=None,
                                    criteria=['agricultural_relevance','independent_comprehension','faithful_span','conditions_and_roles','timeliness','information_density','safety_applicability']),ensure_ascii=False)+'\n')
    disposition = Counter()
    with (out/'r4-review.jsonl').open('w') as f:
        for item in items:
            source = backgrounds.get(item['item_id'])
            evidence = [view.get(cid) for cid in item.get('gold_evidence',[]) if not cid.startswith('ext:')]
            reason = 'safety_scenario_coverage_requires_revision' if item.get('pesticide_safety') else 'masked_span_subtask_pending_expert'
            disposition[reason]+=1
            f.write(json.dumps(dict(item=item,item_sha256=digest(item),proposed_disposition='revise' if item.get('pesticide_safety') else 'retain_as_subtask',reason=reason,
                                   evidence=evidence,background_evidence=source,background_is_answer_support=False if not item['answerable'] else None,
                                   reviews=[],required_reviewers=2 if item.get('pesticide_safety') else 1),ensure_ascii=False)+'\n')
    summary = dict(schema_version=VERSION,run_id=run_id,active_snapshot=pointer['run_id'],corpus_sha256=manifest['corpus_sha256'],
                   counts=dict(counts),by_language=dict(language),by_cohort=dict(by_cohort),quality_reasons=dict(quality),
                   rights_decision_reference_counts=dict(rights),parent_presence=parent_presence,physical_document_counts=physical_counts,
                   cross_split_families=cross,r4_candidates=len(items),r4_pesticide=sum(bool(i.get('pesticide_safety')) for i in items),
                   r4_backgrounds_resolved=len(backgrounds),r4_dispositions=dict(disposition),
                   formal_R1=0,formal_R3=0,formal_R4=0,independent_hit_at_5=None,hit_at_5_ci=None,grounding_rate=None,grounding_ci=None,
                   limitations=['Parent raw hashes and semantic duplicate recall not rerun; parent existence only.',
                                'All chunk hashes and original frozen row signatures checked; language script is not language gold.',
                                'Purpose reference counts are not new rights grants; train/distill/external_teacher remain closed.',
                                'No real expert roster/reviews supplied. No teacher requests made.',
                                'R4 families still present as original evidence in engineering index; v1 formal index prohibition remains unsatisfied.'])
    dump(out/'data_inventory.json',summary)
    db.close();view.close()
    for ref in refs: verify_binding(root,ref)
    # Freeze every generated output; no publication or active pointer change.
    outputs=[binding(root,p) for p in sorted(out.iterdir()) if p.is_file()]
    dump(out/'manifest.json',dict(schema_version=VERSION,run_id=run_id,inputs=refs,outputs=outputs,inventory_path=str((out/'data_inventory.json').relative_to(root))))
    return summary


def accept(root, manifest_path):
    root=Path(root).resolve()
    m=json.loads(Path(manifest_path).read_text())
    if m.get('schema_version') != VERSION: raise ValueError('unknown acceptance evidence protocol')
    for ref in m['inputs']+m['outputs']: verify_binding(root,ref)
    s=json.loads((root/m['inventory_path']).read_text())
    # This baseline ledger carries no release proofs. Never trust editable formal_* counters.
    q=sqlite3.connect((root/Path(m['inventory_path']).parent/'qualification.sqlite').as_uri()+'?mode=ro',uri=True)
    n=q.execute('SELECT count(*) FROM qualification').fetchone()[0]
    if n!=s['counts']['engineering_chunks']: raise ValueError('inventory/database count mismatch')
    q.close()
    return dict(schema_version=VERSION,status='in_progress',R1=dict(status='in_progress',candidate=n,qualified=0,target=1000000),
                R2=dict(status='not_measured',hit_at_5=None,ci=None,target=.85),
                R3=dict(status='blocked_by_rights',formal=0,target=20000,grounding_rate=None,ci=None),
                R4=dict(status='pending_expert_review',candidate=s['r4_candidates'],formal=0,target=500,pesticide_candidates=s['r4_pesticide']),
                missing_evidence=['qualified corpus and per-purpose rights proof','independent expert qrels and measured retrieval',
                                  'approved teacher gate/budget/source egress and calibrated distillation snapshot','real expert reviews and safety coverage'],
                limitation='Baseline diagnostic command fails closed; full future release proof verifier remains to implement.')
