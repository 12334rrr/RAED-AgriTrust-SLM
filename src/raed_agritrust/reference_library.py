"""Materialized, purpose-limited local reading release from frozen evidence.

An operational reference library is not factual/expert R1 acceptance. Source
paragraphs, scope, attribution and every other purpose gate stay explicit.
"""
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import re
import sqlite3
from types import SimpleNamespace

from . import sources
from .auto_release.index_v2 import ShardedBM25Index, build_sharded_index
from .auto_release.ledger_v2 import AutoLedger
from .auto_release.corpus_context import merge
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, file_hash, normalize, text_hash
from .data_pipeline.quality import RISK, PII
from .data_pipeline.store import Store
from .data_pipeline.pipeline import final_record
from .evaluation_reservations import load_active
from .selection_view import unpack, verify
from .source_integrity import active_integrity_view
from .text import CjkBigramTokenizer

VERSION = 'local-reference-library-v1'
NOTICE = '可用于本机原文阅读、引文查找和检索实验；自动核验不等于事实或专家验收。训练、蒸馏、外发和再分发未获本版本放行。'


def serving_binding(root, ref):
    path = verify(root, ref)
    st = path.stat()
    if st.st_size != ref['bytes'] or st.st_mtime_ns != ref['mtime_ns']:
        raise ValueError('reference output metadata changed')


def rights_check(source, as_of):
    reasons = [i.code for i in sources.validate_record(source, as_of=as_of) if i.severity == 'error']
    for purpose in ('download', 'index'):
        denial = sources.gate(source, purpose)
        if denial: reasons.append(purpose + ':' + denial.code)
    if source.get('valid_from', as_of) > as_of or source.get('valid_until', '') < as_of:
        reasons.append('rights_date_outside_validity')
    if source.get('review_mode') != 'auto_verified' or source.get('license_version_conflict'):
        reasons.append('unsupported_rights_review')
    return sorted(set(reasons))


def effective_parent(parent, db):
    """Replay the existing final_record adapter; do not rewrite archived rows."""
    if parent.get('split') == 'unassigned' or 'benchmark_group' not in parent['metadata']:
        return final_record(SimpleNamespace(db=db), deepcopy(parent))
    return parent


def assess(row, parent, source, cfg, reserved, permission=None):
    """Bounded reading-quality rules, never a truth or current-use judgment."""
    text = row['text']; md = parent['metadata']; attr = row.get('source_attribution', {})
    a, b = row['char_start'], row['char_end']
    if (parent['record_id'] != row['record_id'] or parent['doc_id'] != row['doc_id']
            or parent['source_hash'] != row['source_hash'] or text_hash(parent['content']['text']) != row['doc_version']
            or not 0 <= a < b <= len(parent['content']['text']) or parent['content']['text'][a:b] != text
            or text_hash(text) != row['text_sha256']):
        raise ValueError('source/parent/span/hash mismatch')
    reasons = rights_check(source, cfg['as_of'])
    permission = parent['rights'] if permission is None else permission
    if (permission.get('decision_ref') != row.get('rights_decision_ref')
            or any(permission.get('purposes', {}).get(p, {}).get('eligible') is not True for p in ('download', 'index'))
            or permission.get('source_validation_errors')):
        reasons.append('original_purpose_proof_missing')
    if parent.get('record_type') != 'document' or md.get('evidence_class') not in ('research_fulltext', 'encyclopedia_background'):
        reasons.append('not_original_reference_document')
    if md.get('benchmark_or_eval_origin') is not False or md.get('benchmark_group') is not False:
        reasons.append('evaluation_or_unknown_origin')
    if row.get('split') != 'train' or parent.get('split') != 'train' or row['source_family'] in reserved:
        reasons.append('held_out_family_or_split')
    if row.get('language') not in ('zh', 'en'):
        reasons.append('language_not_supported')
    title = attr.get('title', '')
    topical = title in cfg['encyclopedia_titles'] if md.get('evidence_class') == 'encyclopedia_background' else bool(re.search(cfg['research_title_pattern'], title, re.I))
    if not topical: reasons.append('outside_this_reference_batch_topics')
    if not cfg['min_chars'] <= len(text.strip()) <= cfg['max_chars'] or row.get('oversize') is True:
        reasons.append('reading_length_boundary')
    if not re.search(r'[。！？.!?][\s\]）)"\'”’]*$', text):
        reasons.append('sentence_end_unresolved')
    # Source-wide risk checking prevents a harmless-looking child from being
    # presented without its high-risk original setting.
    if RISK.search(parent['content']['text']): reasons.append('high_risk_source')
    if PII.search(text): reasons.append('sensitive_text_signal')
    if '\ufffd' in text or re.search(r'\{\{|\}\}|<\s*(?:script|iframe)\b', text, re.I):
        reasons.append('unresolved_markup_or_decoding')
    for key in ('title', 'authors', 'source_url', 'license_url', 'changes'):
        if not attr.get(key): reasons.append('missing_attribution:' + key)
    if source.get('source_id') != row['source_id'] or not row.get('license'):
        reasons.append('source_identity_or_license_missing')
    return sorted(set(reasons))


def build(root, config_path, run_id):
    root = Path(root).resolve(); config_path = Path(config_path).resolve()
    cfg = json.loads(config_path.read_text())
    if cfg.get('schema_version') != VERSION or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid reference configuration/run')
    out = root/'data/processed/reference-library'/run_id
    out.mkdir(parents=True, exist_ok=False)
    import inspect
    refs = [binding(root, config_path), binding(root, Path(__file__)), binding(root, Path(inspect.getfile(final_record))), binding(root, Path(inspect.getfile(AutoLedger)))]
    reserved, reservation_refs = load_active(root); refs.extend(reservation_refs)
    view = active_integrity_view(root); parents = {}; ledgers = {}; permissions = {}; records = {}; corpus = []; decisions = []; rejected = []; seen = set(); reasons = Counter()
    try:
        for name in ('active-consolidated-index.json', 'active-evidence-roles.json', 'active-title-review.json', 'active-source-integrity.json'):
            p = root/'data/manifests'/name; refs.append(binding(root, p))
            ptr = json.loads(p.read_text())
            if 'manifest' in ptr: refs.append(ptr['manifest'])
        refs.append(binding(root, view.base/'selection.sqlite'))
        ptr = json.loads((root/'data/manifests/active-consolidated-index.json').read_text())
        refs.append(binding(root, root/ptr['consumption_path']))
        for cohort in cfg['cohorts']:
            mp = root/'data/manifests'/cohort/'consumption.json'; m = json.loads(mp.read_text()); refs.append(binding(root, mp))
            ledger_path = root/'data/manifests'/cohort/'sources.auto-verified.json'
            if file_hash(ledger_path) != m['ledger_sha256']: raise ValueError('source ledger differs from release')
            refs.append(binding(root, ledger_path)); ledgers[cohort] = {s['source_id']: s for s in json.loads(ledger_path.read_text())['records']}
            researched_path = root/'data/manifests'/cohort/'sources.researched.json'; refs.append(binding(root, researched_path))
            permissions[cohort] = AutoLedger(root, [], str(researched_path.relative_to(root)), str(ledger_path.relative_to(root)))
        for ordinal, cid, pkey, cohort in view.db.execute('SELECT ordinal,cid,pkey,cohort FROM selected ORDER BY ordinal'):
            if cohort not in ledgers: continue
            row = view.get(cid); md = unpack(view.db.execute('SELECT payload FROM metadata WHERE pkey=?', (pkey,)).fetchone()[0]); pref = md['parent_reference']
            if pref['path'] not in parents:
                path = verify(root, pref); refs.append(binding(root, path)); parents[pref['path']] = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)
            if pkey not in records:
                parent = unpack(parents[pref['path']].execute('SELECT payload FROM records WHERE rid=?', (row['record_id'],)).fetchone()[0])
                if digest(parent) != md['parent_payload_sha256']: raise ValueError('original parent payload changed')
                records[pkey] = parent
            parent = records[pkey]; source = ledgers[cohort].get(row['source_id'])
            if source is None: raise ValueError('row source absent from frozen ledger')
            final_parent = effective_parent(parent, parents[pref['path']])
            permission = permissions[cohort].decisions([row['source_id']])
            failed = assess(row, final_parent, source, cfg, reserved, permission)
            key = normalize(row['text'])
            if not failed and key in seen: failed = ['normalized_exact_duplicate']
            if failed:
                reasons.update(failed); rejected.append(dict(chunk_id=cid, reasons=failed)); continue
            seen.add(key)
            access = dict(status='accepted_auto', purpose='local_reference_reading_and_retrieval',
                          quality_basis=['original_parent_and_span_checked', 'frozen_source_index_rights_checked', 'topic_and_readability_rules_checked', 'held_out_families_excluded'],
                          human_review_performed=False, factual_accuracy='not_measured', formal_R1_qualified=False,
                          purposes={p: dict(eligible=p in ('download', 'index'), reason='source_index_permission_and_reference_rules' if p in ('download', 'index') else 'not_released_by_this_version') for p in sources.PURPOSES}, notice=NOTICE)
            row = dict(row, local_reference=access)
            corpus.append((pkey, row)); decisions.append(dict(chunk_id=cid, row_sha256=digest(row), parent_payload_sha256=digest(parent), parent_reference=pref,
                source_ledger=str((root/'data/manifests'/cohort/'sources.auto-verified.json').relative_to(root)), source_record_sha256=digest(source),
                rights_decision_ref=row['rights_decision_ref'], status='accepted_auto', purpose=access['purpose'], formal_R1_qualified=False))
        if not corpus: raise ValueError('no reference rows passed; refusing empty release')
        # Freeze audit/research evidence and each original raw file actually used.
        used = {(r['consolidation_source_run'], r['source_id']) for _, r in corpus}
        for cohort, sid in sorted(used):
            s = ledgers[cohort][sid]
            for path_key, sha_key in [('audit_ref', 'audit_ref_sha256'), ('research_evidence_ref', 'research_evidence_sha256')]:
                p = verify(root, dict(path=s[path_key], sha256=s[sha_key])); refs.append(binding(root, p))
        print('reference rules accepted', len(corpus), 'excluded', len(rejected), flush=True)
        raw_seen = {r['path'] for r in refs}
        for _, row in corpus:
            raw = row['upstream_locator']['path']
            if raw not in raw_seen:
                print('verify original', raw, flush=True)
                p = verify(root, dict(path=raw, sha256=row['source_hash'])); refs.append(binding(root, p)); raw_seen.add(raw)
        corpus.sort(key=lambda x: (0 if x[1]['language']=='zh' else 1, x[1]['source_attribution']['title'], x[1]['doc_version'], x[1]['char_start'], x[1]['chunk_id']))
        db = sqlite3.connect(out/'library.sqlite'); db.executescript('CREATE TABLE rows(ordinal INTEGER PRIMARY KEY,cid TEXT UNIQUE,pkey TEXT,language TEXT,title TEXT,payload BLOB);CREATE INDEX parent ON rows(pkey);CREATE INDEX lang ON rows(language,ordinal);CREATE TABLE contexts(pkey TEXT PRIMARY KEY,payload BLOB);')
        for n, (pkey, row) in enumerate(corpus, 1): db.execute('INSERT INTO rows VALUES(?,?,?,?,?,?)', (n, row['chunk_id'], pkey, row['language'], row['source_attribution']['title'], Store.pack(row)))
        by_parent = {}
        for pkey, row in corpus: by_parent.setdefault(pkey, []).append(row)
        for pkey, rows in by_parent.items():
            segments, ids = merge(rows)
            db.execute('INSERT INTO contexts VALUES(?,?)', (pkey, Store.pack(dict(segments=segments, chunk_ids=ids, parent_chars=len(records[pkey]['content']['text']), scope='Only released paragraphs; gaps preserve excluded intervals.'))))
        db.commit(); db.close()
        for name, rows in [('records.jsonl', (r for _, r in corpus)), ('accepted-ids.jsonl', decisions), ('excluded.jsonl', rejected)]:
            with (out/name).open('x', encoding='utf-8') as f:
                for row in rows: f.write(json.dumps(row, ensure_ascii=False, sort_keys=True)+'\n')
        build_sharded_index(out/'records.jsonl', out/'index', corpus_sha256=file_hash(out/'records.jsonl'), n_shards=4)
        report = dict(schema_version=VERSION, run_id=run_id, status='ready_for_local_reference', records=len(corpus), documents=len(by_parent),
                      by_language=dict(Counter(r['language'] for _, r in corpus)), excluded=len(rejected), exclusion_reasons=dict(reasons),
                      formal_R1=0, human_review_performed=False, notice=NOTICE, source_snapshot=view.m['output_id'])
        dump(out/'report.json', report)
        refs = list({r['path']: r for r in refs}.values())
        for ref in refs: verify_binding(root, ref)
        outputs = [binding(root, p) for p in sorted(out.rglob('*')) if p.is_file()]
        dump(out/'manifest.json', dict(schema_version=VERSION, run_id=run_id, inputs=refs, outputs=outputs, report=binding(root, out/'report.json'), config=binding(root, config_path),
             accepted_purpose='local_reference_reading_and_retrieval', formal_R1_granted=False))
        return out/'manifest.json'
    finally:
        for db in parents.values(): db.close()
        view.close()


class Library:
    def __init__(self, root, manifest_ref=None):
        self.root = Path(root).resolve()
        if manifest_ref is None:
            manifest_ref = json.loads((self.root/'data/manifests/active-reference-library.json').read_text())['manifest']
        serving_binding(self.root, manifest_ref)
        self.view = manifest_ref['sha256']; self.manifest = json.loads((self.root/manifest_ref['path']).read_text()); self.base = (self.root/manifest_ref['path']).parent
        if self.manifest.get('schema_version') != VERSION or self.manifest.get('accepted_purpose') != 'local_reference_reading_and_retrieval' or self.manifest.get('formal_R1_granted') is not False:
            raise ValueError('unknown reference release scope')
        for ref in self.manifest['outputs']: serving_binding(self.root, ref)
        self.report = json.loads((self.base/'report.json').read_text())
        self.db = sqlite3.connect((self.base/'library.sqlite').as_uri()+'?mode=ro', uri=True)
        self.index = ShardedBM25Index(self.base/'index')

    def close(self): self.db.close(); self.index.close()

    def summary(self): return dict(self.report, view_sha256=self.view)

    def page(self, q='', language='', after=0, limit=10):
        if not isinstance(q, str) or len(q)>120 or language not in ('', 'zh', 'en') or type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=20:
            raise ValueError('invalid reference query/page')
        if q:
            # Restrict members before N, DF and scoring, and retain the full
            # matching result set for pagination (no per-shard top-64 cap).
            allowed = {cid for cid, in self.db.execute('SELECT cid FROM rows'+(' WHERE language=?' if language else ''), (language,) if language else ())}
            lengths = {cid: length for db in self.index._connections() for cid, length in db.execute('SELECT chunk_id,length FROM docs') if cid in allowed}
            terms = Counter(CjkBigramTokenizer(include_unigrams=self.index.manifest['include_unigrams']).tokenize(q))
            postings = {}; df = Counter(); scores = Counter(); n = len(allowed); avg = sum(lengths.values())/n if n else 0
            for shard, db in enumerate(self.index._connections()):
                for term in terms:
                    values = [r for r in db.execute('SELECT chunk_id,tf,length FROM postings WHERE term=?', (term,)) if r[0] in allowed]
                    postings[shard, term] = values; df[term] += len(values)
            for (_, term), values in postings.items():
                if not values: continue
                idf = math.log(1+(n-df[term]+.5)/(df[term]+.5))
                for cid, tf, length in values:
                    scores[cid] += idf*tf*(self.index.k1+1)/(tf+self.index.k1*(1-self.index.b+self.index.b*length/avg))
            ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
            rows = []
            for cid, score in ranked[after:after+limit]:
                ordinal, payload = self.db.execute('SELECT ordinal,payload FROM rows WHERE cid=?', (cid,)).fetchone()
                rows.append(dict(ordinal=ordinal, score=score, record=unpack(payload)))
            return dict(items=rows, total=len(ranked), next_cursor=after+limit if len(ranked)>after+limit else None, view_sha256=self.view)
        condition = ' AND language=?' if language else ''; args = (after, language) if language else (after,)
        rows = self.db.execute('SELECT ordinal,payload FROM rows WHERE ordinal>?'+condition+' ORDER BY ordinal LIMIT ?', (*args, limit+1)).fetchall()
        total = self.db.execute('SELECT count(*) FROM rows'+(' WHERE language=?' if language else ''), (language,) if language else ()).fetchone()[0]
        return dict(items=[dict(ordinal=n, record=unpack(p)) for n,p in rows[:limit]], total=total, next_cursor=rows[limit-1][0] if len(rows)>limit else None, view_sha256=self.view)

    def detail(self, cid, expected_view):
        if expected_view != self.view or not re.fullmatch(r'[0-9a-f]{64}', cid): raise ValueError('stale view or invalid reference ID')
        found = self.db.execute('SELECT pkey,payload FROM rows WHERE cid=?', (cid,)).fetchone()
        if found is None: raise ValueError('record outside this reference release')
        pkey, payload = found
        return dict(record=unpack(payload), context=unpack(self.db.execute('SELECT payload FROM contexts WHERE pkey=?', (pkey,)).fetchone()[0]), view_sha256=self.view)


def verify_release(root, manifest_path):
    """Verify real outputs/membership/spans/purposes; grants no R1 acceptance."""
    root=Path(root).resolve(); path=Path(manifest_path).resolve(); ref=binding(root,path); m=json.loads(path.read_text())
    for r in m['inputs']+m['outputs']: verify_binding(root,r)
    cfg=json.loads((root/m['config']['path']).read_text()); reserved,_=load_active(root)
    library=Library(root,ref); seen=set(); normalized=set(); source_dbs={}; ledgers={}; permissions={}; decisions={}
    try:
        for line in (path.parent/'accepted-ids.jsonl').open():
            d=json.loads(line)
            if d['chunk_id'] in decisions: raise ValueError('duplicate accepted ID')
            decisions[d['chunk_id']]=d
        for line in (path.parent/'records.jsonl').open():
            row=json.loads(line);cid=row['chunk_id'];d=decisions[cid];pref=d['parent_reference']
            if cid in seen or normalize(row['text']) in normalized or digest(row)!=d['row_sha256']: raise ValueError('duplicate or changed reference row')
            seen.add(cid);normalized.add(normalize(row['text']))
            if pref['path'] not in source_dbs: source_dbs[pref['path']]=sqlite3.connect(verify(root,pref).as_uri()+'?mode=ro',uri=True)
            parent=unpack(source_dbs[pref['path']].execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()[0])
            if digest(parent)!=d['parent_payload_sha256']:raise ValueError('reference parent changed')
            if d['source_ledger'] not in ledgers:
                ledgers[d['source_ledger']]={s['source_id']:s for s in json.loads((root/d['source_ledger']).read_text())['records']}
                permissions[d['source_ledger']]=AutoLedger(root,[],str(Path(d['source_ledger']).with_name('sources.researched.json')),d['source_ledger'])
            source=ledgers[d['source_ledger']][row['source_id']]
            if digest(source)!=d['source_record_sha256'] or assess(row,effective_parent(parent,source_dbs[pref['path']]),source,cfg,reserved,permissions[d['source_ledger']].decisions([row['source_id']])):raise ValueError('reference no longer eligible')
            got=library.detail(cid,library.view)['record']
            if got!=row or any(row['local_reference']['purposes'][p]['eligible'] for p in ('train','distill','redistribute','external_teacher')) or row['local_reference']['formal_R1_qualified'] is not False:raise ValueError('record/export/purpose mismatch')
        indexed={cid for db in library.index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')}
        stored={cid for cid, in library.db.execute('SELECT cid FROM rows')}
        if not seen or seen!=indexed or seen!=stored or seen!=set(decisions) or len(seen)!=library.report['records']:raise ValueError('nonempty full index/ID/export coverage differs')
        return dict(schema_version=VERSION,status='passed',records=len(seen),indexed_records=len(indexed),formal_R1=0,purpose=m['accepted_purpose'],notice=NOTICE)
    finally:
        library.close()
        for db in source_dbs.values():db.close()
