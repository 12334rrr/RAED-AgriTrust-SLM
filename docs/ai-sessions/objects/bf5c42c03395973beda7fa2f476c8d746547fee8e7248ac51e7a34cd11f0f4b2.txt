"""Original-JATS math risk inventory over a frozen candidate selection.

This adds a consumer view. Historical producer inputs and their active pointers
remain intact so an already released training corpus can still be replayed.
"""
from collections import Counter
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET

from .acquisition import lease
from .auto_release.canonical_audit import field_signature
from .data_completion import binding, dump, verify_binding
from .data_pipeline import jats
from .data_pipeline.contract import digest, text_hash
from .paragraph_markup_scope import inspect_node, VERSION as MARKUP_VERSION
from .selection_view import unpack, verify, json_rows
from .source_integrity import active_integrity_view

VERSION = 'selected-jats-math-review-v2'
POINTERS = ('active-consolidated-index.json', 'active-evidence-roles.json',
            'active-title-review.json', 'active-source-integrity.json')


def parent_findings(root, parent):
    """Replay complete frozen text/positions, then inspect actual XML nodes."""
    loc = parent['upstream_locator']
    if loc['type'] != 'jats_xml':
        raise ValueError('math source requires original JATS')
    path = verify(root, dict(path=loc['path'], sha256=parent['source_hash']))
    raw = jats.read(path)
    content, md, _, original = jats.content(raw)
    if (content != parent['content'] or md['source_positions'] != parent['metadata']['source_positions']
            or text_hash(original) != parent['original_text_hash']):
        raise ValueError('original JATS text/positions differ from frozen parent')
    tree = ET.fromstring(raw['original_xml']); findings = []
    for pos in md['source_positions']:
        # Tables remain outside this prose check; their structure has a separate
        # exclusion layer. Inspect title and paragraph positions including abstract.
        if pos['kind'] not in ('p', 'title'):
            continue
        node = tree.find('.' + pos['xpath'][len('/article'):])
        if node is None:
            raise ValueError('original math node not found')
        result = inspect_node(node)
        if result['reasons']:
            findings.append(dict(position=pos, **result))
    return findings, binding(root, path)


def overlap_findings(row, findings):
    a, b = row['char_start'], row['char_end']
    if not 0 <= a < b:
        raise ValueError('invalid candidate span')
    result=[]
    for finding in findings:
        pos=finding['position']; title=pos['xpath']=='/article/front/article-meta/title-group/article-title'
        if title or pos['char_start'] < b and pos['char_end'] > a:
            result.append(dict(finding,exposure='source_title_attribution' if title else 'overlapping_source_node'))
    return result


def selected_row(view, selected):
    cid, origin, sha, offset, size = selected
    if not 0 < size <= 64*1024**2:
        raise ValueError('oversized selected source row')
    handle = view.corpora[origin]; handle.seek(offset); row = json.loads(handle.read(size))
    if row['chunk_id'] != cid or field_signature(row) != sha:
        raise ValueError('selected math candidate changed')
    return row


class Scanner:
    def __init__(self, root):
        self.root = Path(root).resolve(); self.view = active_integrity_view(self.root)
        self.dbs = {}; self.refs = {}; self.counts = Counter(); self.reasons = Counter()
        for name in POINTERS:
            p = self.root/'data/manifests'/name; self.add(binding(self.root, p))
            ptr = json.loads(p.read_text())
            self.add(ptr['manifest'] if 'manifest' in ptr else binding(self.root, self.root/ptr['consumption_path']))
        self.add(binding(self.root, self.view.base/'selection.sqlite'))
        for module in (__file__, jats.__file__): self.add(binding(self.root, Path(module)))
        import inspect
        for helper in (inspect_node,field_signature,active_integrity_view,unpack,digest):
            self.add(binding(self.root,Path(inspect.getfile(helper))))

    def add(self, ref):
        previous = self.refs.get(ref['path'])
        if previous is not None and previous != ref: raise ValueError('inconsistent math input binding')
        self.refs[ref['path']] = ref

    def rows(self):
        # All current original candidates are inventoried by source locator, not
        # inferred from the name of a cohort or a training-eligibility decision.
        query = 'SELECT pkey,min(cid),count(*) FROM selected GROUP BY pkey ORDER BY pkey'
        for pkey, cid, n in self.view.db.execute(query):
            md = unpack(self.view.db.execute('SELECT payload FROM metadata WHERE pkey=?', (pkey,)).fetchone()[0])
            first = selected_row(self.view, self.view.db.execute('SELECT cid,origin,row_sha,byte_offset,byte_length FROM selected WHERE cid=?', (cid,)).fetchone())
            self.counts['candidate_chunks_inventoried'] += n
            self.counts['candidate_parents_inventoried'] += 1
            if self.counts['candidate_parents_inventoried'] % 50000 == 0:
                print('math source parents inventoried',self.counts['candidate_parents_inventoried'],flush=True)
            if first['upstream_locator']['type'] != 'jats_xml':
                self.counts['non_jats_chunks_not_math_certified'] += n
                continue
            pref = md['parent_reference']
            if pref['path'] not in self.dbs:
                path = verify(self.root, pref); self.add(binding(self.root, path))
                self.dbs[pref['path']] = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)
            parent = unpack(self.dbs[pref['path']].execute('SELECT payload FROM records WHERE rid=?', (md['parent_record_id'],)).fetchone()[0])
            if digest(parent) != md['parent_payload_sha256'] or parent['record_id'] != first['record_id'] or text_hash(parent['content']['text']) != first['doc_version']:
                raise ValueError('frozen math parent changed')
            findings, raw_ref = parent_findings(self.root, parent); self.add(raw_ref)
            self.counts['jats_parents_replayed'] += 1; self.counts['jats_chunks_in_scope'] += n
            self.counts['jats_risk_nodes'] += len(findings)
            for selected in self.view.db.execute('SELECT cid,origin,row_sha,byte_offset,byte_length FROM selected WHERE pkey=? ORDER BY ordinal', (pkey,)):
                # Check every JATS row, even when its parent has no finding.
                row = selected_row(self.view, selected); a,b = row['char_start'],row['char_end']
                if (row['record_id'] != parent['record_id'] or row['source_hash'] != parent['source_hash'] or row['doc_version'] != first['doc_version']
                        or not 0 <= a < b <= len(parent['content']['text']) or parent['content']['text'][a:b] != row['text'] or text_hash(row['text']) != row['text_sha256']):
                    raise ValueError('math candidate span/source/hash mismatch')
                overlaps = overlap_findings(row, findings)
                if overlaps:
                    self.counts['flagged_chunks'] += 1
                    self.reasons.update({r for f in overlaps for r in f['reasons']})
                    yield dict(chunk_id=row['chunk_id'], pkey=pkey, row_sha256=selected[2], source_hash=row['source_hash'],
                               doc_version=row['doc_version'], source_family=row['source_family'], split=row['split'],
                               parent_reference=pref, parent_record_id=parent['record_id'], parent_payload_sha256=md['parent_payload_sha256'],
                               parent_span=[a,b], text_sha256=row['text_sha256'], source_locator=parent['upstream_locator'],
                               findings=overlaps, numeric_repair_performed=False, formal_R1_qualified=False)
            if self.counts['jats_parents_replayed'] % 1000 == 0:
                print('math originals replayed', self.counts['jats_parents_replayed'], 'flagged windows', self.counts['flagged_chunks'], flush=True)

    def close(self):
        self.view.close()
        for db in self.dbs.values(): db.close()


def build(root, run_id):
    root = Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id): raise ValueError('invalid math run')
    with lease(root/'data/interim'/run_id/'_worker.lock'):
        out = root/'data/processed/source-math'/run_id; out.mkdir(parents=True, exist_ok=False)
        scanner = Scanner(root); db = sqlite3.connect(out/'flags.sqlite')
        db.execute('CREATE TABLE flags(cid TEXT PRIMARY KEY,pkey TEXT NOT NULL,row_sha TEXT NOT NULL,decision_sha TEXT NOT NULL)')
        try:
            with (out/'flagged.jsonl').open('x', encoding='utf-8') as f:
                for row in scanner.rows():
                    f.write(json.dumps(row, ensure_ascii=False, sort_keys=True)+'\n')
                    db.execute('INSERT INTO flags VALUES(?,?,?,?)', (row['chunk_id'], row['pkey'], row['row_sha256'], digest(row)))
            db.commit()
            if scanner.counts['candidate_chunks_inventoried'] != scanner.view.n: raise ValueError('math inventory incomplete')
            report = dict(schema_version=VERSION, status='complete', counts=dict(scanner.counts), by_reason=dict(scanner.reasons),
                          remaining_candidates=scanner.view.n-scanner.counts['flagged_chunks'], formal_R1=0, expert_precision=None, expert_recall=None,
                          scope='Original JATS numeric-base superscripts, numeric Unicode superscripts and rich math; not all mathematical or factual correctness. Non-JATS untouched, not certified.')
            dump(out/'report.json', report)
            for ref in scanner.refs.values(): verify_binding(root, ref)
            dump(out/'manifest.json', dict(schema_version=VERSION, run_id=run_id, markup_version=MARKUP_VERSION,
                 source_snapshot=scanner.view.m['output_id'], selection_sha256=scanner.view.m['selection_sha256'],
                 inputs=list(scanner.refs.values()), outputs=[binding(root,p) for p in sorted(out.iterdir()) if p.is_file()]))
            return out/'manifest.json'
        finally: scanner.close(); db.close()


def check(root, manifest):
    root = Path(root).resolve(); path = Path(manifest).resolve(); m = json.loads(path.read_text())
    if m.get('schema_version') != VERSION or m.get('markup_version') != MARKUP_VERSION: raise ValueError('unknown math review')
    for ref in m['inputs']+m['outputs']: verify_binding(root, ref)
    scanner = Scanner(root); expected = iter(json_rows(path.parent/'flagged.jsonl'))
    db = sqlite3.connect((path.parent/'flags.sqlite').as_uri()+'?mode=ro', uri=True); count=0
    try:
        if m['selection_sha256'] != scanner.view.m['selection_sha256'] or m['source_snapshot'] != scanner.view.m['output_id']: raise ValueError('foreign math selection')
        for row in scanner.rows():
            if next(expected, None) != row: raise ValueError('math original replay membership/decision mismatch')
            got = db.execute('SELECT pkey,row_sha,decision_sha FROM flags WHERE cid=?', (row['chunk_id'],)).fetchone()
            if got != (row['pkey'], row['row_sha256'], digest(row)): raise ValueError('math flag database mismatch')
            count += 1
        if next(expected, None) is not None or db.execute('SELECT count(*) FROM flags').fetchone()[0] != count: raise ValueError('extra math flags')
        report = json.loads((path.parent/'report.json').read_text())
        if report['counts'] != dict(scanner.counts) or report['by_reason'] != dict(scanner.reasons) or report['remaining_candidates'] != scanner.view.n-count: raise ValueError('math report mismatch')
        if any(ref not in m['inputs'] for ref in scanner.refs.values()): raise ValueError('unbound math source')
        return dict(report, status='passed')
    finally: scanner.close(); db.close()


def apply_mask(view, manifest_ref, review=False):
    """Mask before scoring/context; preserve the frozen historical producer."""
    verify_binding(view.root, manifest_ref)
    m = json.loads(verify(view.root, manifest_ref).read_text())
    if m.get('schema_version') != VERSION or m.get('selection_sha256') != view.m['selection_sha256'] or m.get('source_snapshot') != view.m['output_id']:
        raise ValueError('math mask not bound to candidate selection')
    for name in POINTERS:
        ref = next(r for r in m['inputs'] if r['path'] == 'data/manifests/'+name); verify_binding(view.root, ref)
    ref = next(r for r in m['outputs'] if r['path'].endswith('/flags.sqlite')); verify_binding(view.root, ref)
    view.db.execute('ATTACH DATABASE ? AS mathdb', (verify(view.root, ref).as_uri()+'?mode=ro',))
    if view.db.execute('SELECT count(*) FROM mathdb.flags f WHERE NOT EXISTS(SELECT 1 FROM selected s WHERE s.cid=f.cid AND s.pkey=f.pkey AND s.row_sha=f.row_sha)').fetchone()[0]:
        raise ValueError('foreign math flagged members')
    view.db.execute('PRAGMA query_only=OFF')
    sql=view.db.execute("SELECT sql FROM sqlite_temp_master WHERE type='view' AND name='selected'").fetchone()[0]
    view.db.execute('CREATE TEMP VIEW pre_math_selected AS '+re.split(r'\bAS\b',sql,maxsplit=1,flags=re.I)[1])
    view.db.execute('DROP VIEW selected')
    view.db.execute('CREATE TEMP VIEW selected AS SELECT s.* FROM pre_math_selected s WHERE '+('' if review else 'NOT ')+'EXISTS(SELECT 1 FROM mathdb.flags f WHERE f.cid=s.cid)')
    view.db.execute('PRAGMA query_only=ON')
    view.allowed = {}; view.n,view.total_length = view.db.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone()
    view.math_manifest = manifest_ref
    return view


def active_math_view(root, scope='agri_candidate'):
    if scope not in ('agri_candidate','math_review'): raise ValueError('unknown math candidate scope')
    root=Path(root).resolve(); view=active_integrity_view(root)
    try:
        ptr=json.loads((root/'data/manifests/active-source-math.json').read_text())
        return apply_mask(view, ptr['manifest'], review=scope=='math_review')
    except BaseException: view.close(); raise
