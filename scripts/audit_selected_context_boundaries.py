"""Audit every selected parent/span, distinguishing gaps from child boundaries.

Does not rewrite a source, relax a purpose gate or award qualified R1 records.
The per-parent evidence stays in local interim storage; report has no body text.
"""
import argparse
from collections import Counter, defaultdict
from itertools import groupby
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from raed_agritrust.data_pipeline.context_boundaries import VERSION, coverage
from raed_agritrust.data_pipeline.contract import digest, file_hash, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.selection_view import View, unpack, verify


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(root, run_id, work, output):
    require(not sys.flags.optimize, 'Python optimization is unsupported')
    root = root.resolve()
    require(re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id), 'invalid run ID')
    work, output = work.resolve(), output.resolve()
    require(work.is_relative_to(root/'data/interim'), 'evidence must remain local interim')
    require(output.is_relative_to(root/'docs/research'), 'report path outside research')
    require(not output.exists(), 'report already exists')
    work.mkdir(parents=True, exist_ok=True)
    evidence = work/'_parent-coverage.jsonl'
    require(not evidence.exists(), 'evidence already exists')
    def space():
        require(shutil.disk_usage(root).free >= 100*1024**3, '100 GiB disk reserve reached')
    space()
    mp = root/'data/manifests'/run_id/'consumption.json'
    mr = dict(path=str(mp.relative_to(root)), sha256=file_hash(mp))
    m = json.loads(mp.read_text())
    base = root/'data/processed/acquisition-release'/run_id
    require(file_hash(base/'consumption.json') == mr['sha256'], 'published manifest mismatch')
    refs = [mr, dict(path=str((base/'selection.sqlite').relative_to(root)), sha256=m['selection_sha256'])]
    refs += [r for origin in m['index_sources'] for r in origin['dependencies']]
    refs += list(m['parent_references'].values())
    refs = list({r['path']: r for r in refs}.values())
    for ref in refs:
        verify(root, ref)
    source_paths = [Path(__file__).resolve(), root/'src/raed_agritrust/data_pipeline/context_boundaries.py',
                    root/'src/raed_agritrust/data_pipeline/reading_units.py', root/'src/raed_agritrust/selection_view.py']
    code = [dict(path=str(p.relative_to(root)), sha256=file_hash(p)) for p in source_paths]
    counts, by_cohort, samples = Counter(), defaultdict(Counter), defaultdict(list)
    connections = {}
    view = View(root, m, base)
    try:
        query = view.db.execute('SELECT pkey,cid,cohort FROM selected ORDER BY pkey,ordinal')
        with evidence.open('x', encoding='utf-8') as dest:
            for pkey, group in groupby(query, key=lambda x: x[0]):
                members = list(group)
                md = unpack(view.db.execute('SELECT payload FROM metadata WHERE pkey=?', (pkey,)).fetchone()[0])
                pref = md['parent_reference']
                require(all(m['parent_references'][c] == pref for _, _, c in members), 'parent cohort binding mismatch')
                if pref['path'] not in connections:
                    path = verify(root, pref)
                    connections[pref['path']] = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)
                found = connections[pref['path']].execute('SELECT payload FROM records WHERE rid=?', (md['parent_record_id'],)).fetchone()
                require(found is not None, 'frozen parent absent')
                parent = unpack(found[0]); text = parent['content']['text']
                require(digest(parent) == md['parent_payload_sha256'] and len(text) == md['parent_chars'], 'frozen parent metadata mismatch')
                version = text_hash(text)
                spans = []
                for _, cid, cohort in members:
                    row = view.get(cid); a, b = row['char_start'], row['char_end']
                    require(parent['record_id'] == row['record_id'] and parent['doc_id'] == row['doc_id']
                            and parent['source_hash'] == row['source_hash'] and version == row['doc_version']
                            and 0 <= a < b <= len(text) and text[a:b] == row['text'], 'selected source span mismatch')
                    spans.append((a, b))
                result = coverage(text, spans)
                metrics = Counter(parents=1, chunks=len(members))
                for key in ('parent_chars', 'covered_chars', 'missing_chars', 'missing_nonwhitespace_chars',
                            'overlap_chars', 'start_inside_latin_word', 'end_inside_latin_word',
                            'start_inside_reading_unit', 'end_inside_reading_unit'):
                    metrics[key] += result[key]
                for key in ('complete_archived_parent', 'all_nonwhitespace_covered'):
                    metrics[key+'_parents'] += int(result[key])
                metrics['parents_with_nonwhitespace_gaps'] += int(result['missing_nonwhitespace_chars'] > 0)
                for key in ('start_inside_latin_word', 'end_inside_latin_word', 'start_inside_reading_unit', 'end_inside_reading_unit'):
                    metrics['parents_with_'+key] += int(result[key] > 0)
                    if result[key] and len(samples[key]) < 3:
                        samples[key].append(dict(parent_key=pkey, chunk_id=members[0][1], cohort=members[0][2]))
                counts.update(metrics); by_cohort[members[0][2]].update(metrics)
                dest.write(json.dumps(dict(parent_key=pkey, record_id=parent['record_id'], doc_version=version,
                                          cohort=members[0][2], **result), ensure_ascii=False, sort_keys=True)+'\n')
                if counts['parents'] % 10000 == 0:
                    space()
                    atomic_json(work/'_status.json', dict(status='running', at=now(), counts=dict(counts)))
                    print('parents', counts['parents'], 'chunks', counts['chunks'], flush=True)
        require(counts['chunks'] == m['index_eligible_chunks'] and counts['parents'] == m['parent_contexts'], 'incomplete selected coverage')
        require(counts['covered_chars'] + counts['missing_chars'] == counts['parent_chars'], 'global conservation failed')
        for ref in refs + code:
            require(file_hash(root/ref['path']) == ref['sha256'], 'frozen dependency changed')
        report = dict(schema_version=VERSION, at=now(), status='complete', run_id=run_id,
                      corpus_sha256=m['corpus_sha256'], manifest=mr, selection_sha256=m['selection_sha256'],
                      all_selected_chunks_and_parent_spans_reverified=True, counts=dict(counts),
                      by_cohort={k: dict(v) for k, v in by_cohort.items()}, examples=dict(samples),
                      evidence=dict(path=str(evidence.relative_to(root)), sha256=file_hash(evidence), bytes=evidence.stat().st_size),
                      frozen_dependencies=refs, code=code, formal_R1=0,
                      scope='Full frozen selected membership and exact parent-span coverage. A gap is an unselected source interval, not proof of a parser truncation; reason requires the frozen quality/rights decisions. Reading-unit and Latin word signals are diagnostics, not calibrated linguistic judgments. Full archived coverage does not prove upstream document completeness, factual quality, agronomic applicability, semantic uniqueness, or qualified R1.')
        output.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(output, report)
        atomic_json(work/'_status.json', dict(status='complete', at=now(), report=str(output.relative_to(root)), counts=dict(counts)))
        print(json.dumps(dict(status='complete', counts=dict(counts)), ensure_ascii=False), flush=True)
    finally:
        view.close()
        for db in connections.values():
            db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit(args.root, args.run_id, args.work, args.output)
