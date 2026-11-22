"""Freeze original test evidence for substantive R4 evaluation item construction."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.knowledge_quality import safety_findings
from raed_agritrust.retrieval_annotation_scope import open_annotation_view
from raed_agritrust.selection_view import unpack
from raed_agritrust.source_math import overlap_findings, parent_findings

DIMENSIONS = ('fact_entity', 'numeric_unit', 'condition_timeliness', 'evidence_citation')
VERSION = 'r4-general-original-test-pool-v1'


def read_jsonl(path):
    with path.open() as stream:
        yield from map(json.loads, stream)


def source_keys(record):
    attribution = record.get('source_attribution') or {}
    doi = attribution.get('doi') if isinstance(attribution, dict) else None
    keys = [('family', record['source_family']), ('sha', record['source_hash'])]
    if doi:
        keys.append(('doi', doi.strip().casefold().removeprefix('https://doi.org/')))
    return keys


def training_keys():
    live = ROOT / 'data/processed/codex-preparation/codex-preparation-20261117-01'
    database = live / 'jobs.sqlite'
    inputs = json.loads((live / 'inputs.json').read_text())
    # The payloads of this live queue are frozen at ingestion. Processing only
    # changes status and result. Authenticate that membership by logical hash.
    db = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)
    keys = set()
    rolling = sha256()
    total = 0
    try:
        for (value,) in db.execute('SELECT payload FROM jobs ORDER BY id'):
            record = json.loads(value)
            if record['split'] != 'train':
                raise ValueError('non-train material in training source queue')
            for key in source_keys(record):
                keys.add(key)
            rolling.update((digest(record) + '\n').encode())
            total += 1
    finally:
        db.close()
    if total != inputs['counts']['prepared']:
        raise ValueError('training source membership incomplete')
    prior = ROOT / 'data/processed/flash-grounded-pilot/flash-grounded-20261117-01'
    ref = binding(ROOT, prior / 'sources.jsonl')
    for row in read_jsonl(ROOT / ref['path']):
        keys.update(source_keys(row['record']))
    return keys, dict(rows=total, source_membership_sha256=rolling.hexdigest(),
                      inputs=binding(ROOT, live / 'inputs.json'), prior_sources=ref)


class SourceGate:
    def __init__(self, training):
        self.training = training
        self.raw = {}
        self.parents = {}
        self.databases = {}

    def close(self):
        for db in self.databases.values():
            db.close()

    def check(self, record, replay_parent):
        if record['split'] != 'test':
            return 'source_is_not_test'
        if (record.get('license') != 'CC-BY-4.0' or not record.get('source_id', '').startswith('pmc-')
                or not record.get('rights_decision_ref')):
            return 'external_processing_scope_not_established'
        if set(source_keys(record)) & self.training:
            return 'linked_to_train_source_family_doi_or_original'
        text = record['text']
        if len(text.strip()) < 240:
            return 'too_short_for_substantive_item'
        if safety_findings(text):
            return 'route_to_safety_scope'
        if text_hash(text) != record['text_sha256']:
            raise ValueError('test evidence text hash differs')
        raw = ROOT / record['upstream_locator']['path']
        if raw not in self.raw:
            ref = binding(ROOT, raw)
            xml = ElementTree.parse(raw).getroot()
            url = 'creativecommons.org/licenses/by/4.0'
            granted = any(url in value for node in xml.findall('./front/article-meta/permissions/license')
                          for element in node.iter() for value in element.attrib.values())
            self.raw[raw] = ref, granted
        ref, granted = self.raw[raw]
        if ref['sha256'] != record['source_hash']:
            raise ValueError('original JATS hash differs')
        if not granted:
            return 'primary_permission_unresolved'
        if replay_parent:
            metadata = record['context_metadata_provenance']
            path = ROOT / metadata['parent_reference']['path']
            key = path, metadata['parent_record_id']
            if key not in self.parents:
                if path not in self.databases:
                    self.databases[path] = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
                found = self.databases[path].execute('SELECT payload FROM records WHERE rid=?', (key[1],)).fetchone()
                if found is None:
                    raise ValueError('test parent missing')
                parent = unpack(found[0])
                findings, _ = parent_findings(ROOT, parent)
                self.parents[key] = parent, findings
            parent, findings = self.parents[key]
            start, end = record['char_start'], record['char_end']
            if (parent['content']['text'][start:end] != text
                    or text_hash(parent['content']['text']) != record['doc_version']):
                raise ValueError('test parent span differs')
            if overlap_findings(record, findings):
                return 'source_math_requires_review'
        return None


def build(run_id, last_wave):
    out = ROOT / 'data/processed/r4-general-pool' / run_id
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('immutable test pool exists')
        old = ROOT / 'data/eval/r4-test-source-candidates-20261104-03'
        annotation = ROOT / 'data/processed/retrieval-annotation-scope/retrieval-annotation-scope-20261104-01/manifest.json'
        manifest = json.loads((old / 'manifest.json').read_text())
        refs = [binding(ROOT, path) for path in (Path(__file__), old / 'manifest.json', annotation)]
        refs.extend([manifest['items_file'], manifest['source_bindings']])
        for ref in refs:
            verify_binding(ROOT, ref)
        old_bindings = {item['item_id']: item['source'] for item in read_jsonl(old / 'source_bindings.jsonl')}
        training, train_ref = training_keys()
        refs += [train_ref['inputs'], train_ref['prior_sources']]
        gate = SourceGate(training)
        decisions, records = [], []
        seen, family_dims = set(), defaultdict(set)
        used_spans = defaultdict(list)

        def add(record, origin, proposed_dimension=None, prior_id=None):
            reason = gate.check(record, origin == 'legacy')
            family = record['source_family']
            checksum = text_hash(' '.join(record['text'].split()))
            stage = 'accepted'
            dimension = proposed_dimension
            if reason is None and origin != 'legacy':
                available = sorted(set(DIMENSIONS) - family_dims[family])
                if not available:
                    reason = 'four_dimension_family_coverage_already_reached'
                else:
                    dimension = available[int(record['chunk_id'][:8], 16) % len(available)]
            if reason is None and checksum in seen:
                reason = 'duplicate_context'
            start, end = record['char_start'], record['char_end']
            if reason is None and any(start < b and a < end for a, b in used_spans[(family, record['doc_version'])]):
                reason = 'overlapping_passage_in_family'
            if reason is not None:
                stage = 'held_out_of_model_queue'
            else:
                seen.add(checksum)
                family_dims[family].add(dimension)
                used_spans[(family, record['doc_version'])].append((start, end))
                records.append(dict(id=digest([VERSION, origin, record['chunk_id'], dimension]),
                                    origin=origin, prior_item_id=prior_id, dimension=dimension, record=record))
            decisions.append(dict(origin=origin, item_id=prior_id, chunk_id=record['chunk_id'],
                                  status=stage, reason=reason, dimension=dimension))

        try:
            view = open_annotation_view(ROOT, binding(ROOT, annotation), 'test')
            try:
                old_items = list(read_jsonl(old / 'items.jsonl'))
                if digest(old_items) != manifest['items_sha256'] or len(old_items) != len(old_bindings):
                    raise ValueError('old test inventory changed')
                for item in old_items:
                    source = old_bindings[item['item_id']]
                    record = view.get(source['chunk_id'])
                    if (record['text'] != item['context'] or record['source_family'] != item['source_family']
                            or record['text_sha256'] != source['text_sha256']):
                        raise ValueError('prior item no longer matches original source')
                    add(record, 'legacy', item['labels'][0], item['item_id'])
            finally:
                view.close()
            for wave in range(1, last_wave + 1):
                origin = f'pmc-{wave:03d}'
                batch = ROOT / f'data/processed/pmc-continuation-screen/pmc-data-screen-20261117-01-w{wave:03d}'
                wave_manifest = batch / 'manifest.json'
                refs.append(binding(ROOT, wave_manifest))
                meta = json.loads(wave_manifest.read_text())
                quarantine = next(ref for ref in meta['outputs'] if ref['path'].endswith('/quarantine.jsonl'))
                verify_binding(ROOT, quarantine)
                refs.append(quarantine)
                # The earlier screen replayed parents, demonstrated the scope
                # finding, and published per-record identity plus decision.
                fresh = [entry['record'] for entry in read_jsonl(ROOT / quarantine['path'])
                         if entry['reasons'] == ['heldout_or_nonproduction']
                         and entry['source_span_verified'] and entry['source_math_checked']
                         and entry['record']['split'] == 'test']
                fresh.sort(key=lambda row: digest([VERSION, row['chunk_id']]))
                for record in fresh:
                    add(record, origin)
        finally:
            gate.close()
        refs.extend(ref for ref, _ in gate.raw.values())
        refs = list({ref['path']: ref for ref in refs}.values())
        for ref in refs:
            verify_binding(ROOT, ref)
        # Order independent evidence round-robin by target dimension. The
        # first complete batches already exercise all four scoring dimensions.
        records.sort(key=lambda row: digest([VERSION, row['id']]))
        by_dimension = defaultdict(list)
        for row in records:
            by_dimension[row['dimension']].append(row)
        ordered = []
        for ordinal in range(max(map(len, by_dimension.values()), default=0)):
            for dimension in DIMENSIONS:
                if ordinal < len(by_dimension[dimension]):
                    ordered.append(by_dimension[dimension][ordinal])
        for name, rows in (('sources.jsonl', ordered), ('decisions.jsonl', decisions)):
            with (out / name).open('w') as stream:
                for row in rows:
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        report = dict(version=VERSION, prepared=len(records), source_families=len({row['record']['source_family'] for row in records}),
                      dimensions=Counter(row['dimension'] for row in records), prepared_by_origin=Counter(row['origin'] for row in records),
                      scan_outcomes=Counter(row['reason'] or 'accepted' for row in decisions), legacy_items=len(old_bindings),
                      through_wave=last_wave, training_membership=train_ref, split='test', formal_R4_qualified=0)
        atomic_json(out / 'report.json', report)
        atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=[
            binding(ROOT, out / name) for name in ('sources.jsonl', 'decisions.jsonl', 'report.json')]))
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--last-wave', required=True, type=int)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.run_id) or not 1 <= args.last_wave <= 145:
        parser.error('invalid run parameters')
    print(json.dumps(build(args.run_id, args.last_wave), ensure_ascii=False), flush=True)
