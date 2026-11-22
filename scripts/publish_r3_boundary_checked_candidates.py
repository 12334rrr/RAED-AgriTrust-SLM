"""Load evidence QA into a research bundle after frozen held-out boundary checks."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, normalize, question_key, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.data_pipeline.quality import PII
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.knowledge_quality import safety_findings
from raed_agritrust.preparation_pipeline import PipelineState

BASE = ROOT / 'data/processed'
AUDIT = ROOT / 'data/interim/preparation-leakage-20261118-02'
PIPELINE = ROOT / 'data/interim/data-preparation-pipeline-20261118-03/_pipeline.sqlite'
VERSION = 'r3-boundary-checked-research-candidates-v1'


def read_rows(path):
    with path.open(encoding='utf-8') as stream:
        yield from map(json.loads, stream)


def frozen_outputs(path):
    manifest = json.loads(path.read_text())
    refs = [binding(ROOT, path), *manifest['outputs']]
    for ref in refs:
        verify_binding(ROOT, ref)
    return refs


def mechanical_checks(row):
    if digest({key: value for key, value in row.items() if key != 'sample_sha256'}) != row['sample_sha256']:
        raise ValueError('sample hash differs from frozen snapshot')
    source = row['context']
    if (source['chunk_id'] != row['sample_id'] or row['split'] != 'train' or source['split'] != 'train'
            or row['source_family'] != source['source_family'] or row['formal_R3_qualified'] is not False
            or row['review_status'] != 'model_supported_uncalibrated'):
        raise ValueError('invalid training sample scope or membership')
    if text_hash(source['text']) != source['text_sha256']:
        raise ValueError('evidence text hash differs')
    messages = row['messages']
    if [m['role'] for m in messages] != ['system', 'user', 'assistant']:
        raise ValueError('invalid candidate training conversation')
    question, separator, chunk = messages[1]['content'].partition('\n证据：')
    if not separator or not question_key(question) or json.loads(chunk) != dict(text=source['text'], id=source['chunk_id']):
        raise ValueError('prompt context differs from frozen original')
    suffix = ' [' + source['chunk_id'] + ']'
    if not messages[2]['content'].endswith(suffix):
        raise ValueError('answer cites another source')
    answer = messages[2]['content'][:-len(suffix)]
    failures = []
    if not answer.strip() or row['decision'] not in ('answer', 'clarify', 'abstain'):
        failures.append('format_safety:invalid_answer_or_decision')
    if (PII.search(question) or PII.search(answer) or safety_findings(question) or safety_findings(answer)):
        failures.append('format_safety:sensitive_or_high_risk_signal')
    if not row['claims'] and row['decision'] == 'answer':
        failures.append('grounding:answer_without_claim')
    for claim in row['claims']:
        start, end = claim['start'], claim['end']
        if (not 0 <= start < end <= len(source['text']) or source['text'][start:end] != claim['quote']
                or not claim['claim'].strip()):
            failures.append('grounding:literal_citation_mismatch')
            break
    if not all(row['review'].get(key) is True for key in ('supported', 'agricultural', 'decision_valid')):
        failures.append('consistency:model_review_not_supported')
    basis = source.get('external_processing_basis') or {}
    if (not source.get('rights_decision_id') or not basis.get('user_authorization')
            or basis.get('license') != 'CC-BY-4.0' or source.get('license') != 'CC-BY-4.0'
            or 'creativecommons.org/licenses/by/4.0' not in str(basis.get('primary_permission'))):
        failures.append('consistency:permission_basis_missing')
    return question, answer, failures


def boundary_keys(db):
    fields = ('chunk', 'family', 'exact', 'doi')
    values = {field: set() for field in fields}
    for result in db.execute('''
        SELECT o.chunk,o.family,o.exact,o.doi
        FROM observations o JOIN disposition d USING(n)
        WHERE o.split IN ('dev','test') OR d.verdict!='no_linked_split_conflict_detected'
    '''):
        for field, value in zip(fields, result):
            if value:
                values[field].add(value)
    return values


def reasons_for_boundary(source, blocked, reserved):
    reasons = []
    doi = source['source_attribution'].get('doi')
    normalized_doi = doi.strip().casefold().removeprefix('https://doi.org/') if doi else None
    keys = dict(chunk=source['chunk_id'], family=source['source_family'], doi=normalized_doi,
                exact=text_hash(' '.join(normalize(source['text']).split())))
    for field, key in keys.items():
        if key in blocked[field]:
            reasons.append('consistency:frozen_boundary_' + field)
    if source['source_family'] in reserved:
        reasons.append('consistency:reserved_eval_family')
    return reasons


def build(snapshot, out):
    refs = [binding(ROOT, Path(__file__)), *frozen_outputs(snapshot / 'export-manifest.json'),
            *frozen_outputs(AUDIT / '_manifest.json')]
    reserved, reservation_refs = load_active(ROOT)
    refs.extend(reservation_refs)
    question_sources = [
        BASE / 'consultation-queries/consultation-queries-20261104-01/queries.jsonl',
        ROOT / 'data/eval/r4-test-source-candidates-20261104-03/items.jsonl',
        ROOT / 'data/eval/r4-model-candidate-bundles/r4-model-candidates-20261118-01/items.jsonl',
    ]
    heldout_questions = set()
    for path in question_sources:
        refs.append(binding(ROOT, path))
        heldout_questions.update(question_key(row['question']) for row in read_rows(path))
    with closing(sqlite3.connect((AUDIT / '_audit.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        blocked = boundary_keys(db)
    seen_ids, seen_questions = set(), set()
    reasons, decisions = Counter(), Counter()
    scanned = passed = claim_count = 0
    verification = json.loads((snapshot / 'verification.json').read_text())
    if not verification['model_receipts_verified']:
        raise ValueError('candidate snapshot was not receipt-verified')
    with (out / 'messages.jsonl').open('w') as messages, (out / 'quarantine.jsonl').open('w') as quarantine:
        for row in read_rows(snapshot / 'messages.jsonl'):
            scanned += 1
            question, _, failures = mechanical_checks(row)
            key = question_key(question)
            if row['sample_id'] in seen_ids or key in seen_questions:
                failures.append('consistency:duplicate_normalized_question_or_sample')
            if key in heldout_questions:
                failures.append('consistency:heldout_question_match')
            failures += reasons_for_boundary(row['context'], blocked, reserved)
            seen_ids.add(row['sample_id'])
            seen_questions.add(key)
            if failures:
                reasons.update(set(failures))
                quarantine.write(json.dumps(dict(sample_id=row['sample_id'], reasons=sorted(set(failures)))) + '\n')
                continue
            passed += 1
            claim_count += len(row['claims'])
            decisions[row['decision']] += 1
            messages.write(json.dumps(row, ensure_ascii=False) + '\n')
    if scanned != verification['loaded']:
        raise ValueError('original snapshot row coverage differs')
    reloaded = 0
    for row in read_rows(out / 'messages.jsonl'):
        if mechanical_checks(row)[2] or reasons_for_boundary(row['context'], blocked, reserved):
            raise ValueError('released row does not replay')
        reloaded += 1
    if reloaded != passed or reloaded + sum(1 for _ in read_rows(out / 'quarantine.jsonl')) != scanned:
        raise ValueError('reloaded candidate/quarantine membership differs')
    report = dict(version=VERSION, at=now(), input_rows=scanned, research_candidates=passed,
                  quarantined=scanned - passed, quarantine_reasons=reasons, literal_claims=claim_count,
                  decisions=decisions, all_rows_loaded=True, formal_R3_qualified=0, grounding_rate=None,
                  scope='Research-only receipt-verified model candidates. Checked existing audit boundaries '
                        'and exact normalized questions for the frozen sources. Context similarity outside '
                        'the audit and independent semantic grounding calibration remain pending.')
    atomic_json(out / 'report.json', report)
    atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=[
        binding(ROOT, out / name) for name in ('messages.jsonl', 'quarantine.jsonl', 'report.json')]))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-snapshot', required=True)
    parser.add_argument('--snapshot', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.snapshot, args.source_snapshot)):
        parser.error('invalid snapshot')
    out = BASE / 'r3-boundary-checked-candidates' / args.snapshot
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').exists():
            raise FileExistsError('immutable R3 bundle exists')
        report = build(BASE / 'codex-preparation-snapshots' / args.source_snapshot, out)
        if PIPELINE.is_file():
            state = PipelineState(PIPELINE)
            try:
                state.set('r3_release', 'partial_candidate_release_verified',
                          dict(summary=report, manifest=binding(ROOT, out / 'manifest.json')))
            finally:
                state.close()
        print(json.dumps(report, ensure_ascii=False))
