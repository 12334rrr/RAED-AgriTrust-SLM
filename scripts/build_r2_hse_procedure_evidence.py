"""Freeze licensed original HSE procedure text for held-out R2 evidence review."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index, build_sharded_index
from raed_agritrust.consultation_queries import query_signature
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest, normalize, text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.govuk_content import html_text
from raed_agritrust.near_duplicate_audit import band_value, shingles, signature, tokens

VERSION = 'r2-hse-procedure-evidence-v1'
CONFIG = ROOT / 'configs/acquisition/r2-hse-procedures-20261123.json'
AUDIT = ROOT / 'data/interim/preparation-leakage-pmc-w011'
BASE = ROOT / 'data/processed'
REVIEW = BASE / 'r2-model-review-bundles/retrieval-pmc-expansion-20261122-01'
GAPS = BASE / 'r2-source-gaps/retrieval-pmc-expansion-20261122-01'
ORIGIN = 'https://www.hse.gov.uk'
BODY = re.compile(rb'<!-- InstanceBeginEditable name="content" -->(.*?)<!-- InstanceEndEditable -->', re.S)
NON_TEXT = re.compile(rb'<(aside|nav|figure|table|blockquote)\b[^>]*>.*?</\1\s*>', re.S | re.I)
RIGHTS_SIGNAL = re.compile(r'\b(?:all rights reserved|third.party copyright|copyright|reproduced with)\b|©', re.I)
CONTACT = re.compile(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|\b(?:phone|telephone|fax):', re.I)
SPLIT_BY_PAGE = {
    'label': 'dev', 'register': 'dev', 'product-faq': 'dev', 'expiry': 'dev',
    'agriculture': 'dev', 'mapp': 'test', 'notice': 'test', 'drift': 'test', 'lerap': 'test',
    'worker-exposure': 'test', 'efficacy': 'test',
}
# Anchors point to procedural scope. Product identities and parameters stay unset.
ANCHORS = {
    'safety_clarify': ('label', r'what pests|crop or situation'),
    'safety_unit': ('label', r'concentrations|application rate'),
    'safety_phi': ('label', r'harvest or re.entry'),
    'safety_validity': ('expiry', r'expiry dates for sale|authorisation end'),
    'safety_conflict': ('label', r'consistent with the statutory|relevant notice of authorisation'),
    'evidence_role': ('label', r'conditions of use|relevant notice of authorisation'),
    'pollinator_safety': ('notice', r'environmental protection|conditions of use'),
    'drift_safety': ('drift', r'label.*buffer zones|type of sprayer'),
    'label_identity': ('mapp', r'unique product registration number|clearly visible'),
    'formulation_scope': ('mapp', r'major change to its identity or to its formulation|different formulations'),
    'resistance_management': ('efficacy', r'resistance issues|resistance management'),
    'biocontrol_safety': ('efficacy', r'integrated control programmes'),
    'seed_treatment_label': ('notice', r'conditions of use|crops and/or situations'),
    'worker_reentry': ('worker-exposure', r'enter an area that has been treated|worker exposure'),
    'instruction_conflict': ('notice', r'statutory conditions|conditions of use'),
}


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open() as stream:
        yield from map(json.loads, stream)


def text_projection(raw):
    matched = list(BODY.finditer(raw))
    if len(matched) != 1:
        raise ValueError('official narrative template is missing or ambiguous')
    body = NON_TEXT.sub(b'', matched[0][1])
    if NON_TEXT.search(body) or re.search(rb'<(?:script|iframe|video|audio)\b', body, re.I):
        raise ValueError('unresolved media or active content in narrative')
    # Text coordinates refer to this exact, reproducible HTML projection.
    return html_text(body.decode('utf-8')), list(matched[0].span(1))


def sections(text, cap=1700):
    offset, start, end = 0, None, None
    for line in text.splitlines(keepends=True):
        clean = line.rstrip('\n')
        next_end = offset + len(clean)
        safe = clean and not (RIGHTS_SIGNAL.search(clean) or CONTACT.search(clean) or '\ufffd' in clean)
        if not safe or (start is not None and next_end - start > cap):
            if start is not None and end - start >= 100:
                yield start, end
            start, end = None, None
        if safe and len(clean) <= cap:
            start = offset if start is None else start
            end = next_end
        offset += len(line)
    if start is not None and end - start >= 100:
        yield start, end


def near_conflict(db, row):
    text, split = row['text'], row['split']
    exact = text_hash(' '.join(normalize(text).split()))
    existing = db.execute('SELECT 1 FROM observations WHERE exact=? AND split<>? LIMIT 1', (exact, split)).fetchone()
    if existing:
        return 'exact_cross_split'
    features = shingles(tokens(text), 3)
    if len(features) < 20:
        return None
    fingerprint = signature(features)
    for band in range(4):
        for packed, token_bytes in db.execute("""SELECT o.signature,o.token_data FROM bands b
                    JOIN observations o ON o.n=b.n WHERE b.band=? AND b.key=? AND o.split<>?""",
                    (band, band_value(fingerprint, band), split)):
            if (int.from_bytes(packed, 'big') ^ fingerprint).bit_count() > 3:
                continue
            other = shingles(json.loads(zlib.decompress(token_bytes)), 3)
            if len(features & other) * 100 >= len(features | other) * 90:
                return 'lexical_cross_split'
    return None


def bind_outputs(manifest, refs):
    refs.append(binding(ROOT, manifest))
    for ref in read(manifest)['outputs']:
        verify_binding(ROOT, ref)
        refs.append(ref)


def acquire_proof(cfg, refs):
    work = ROOT / 'data/interim' / cfg['run']
    plan, receipt = work / '_plan.json', work / '_status.json'
    state = read(receipt)
    if state['status'] != 'snapshot_complete' or state['plan_sha256'] != digest(read(plan)):
        raise ValueError('official originals were not fully verified')
    refs.extend(binding(ROOT, path) for path in (plan, receipt))
    raw = {}
    sources = {name: ORIGIN + path for name, path in cfg['sources'].items()}
    sources.update(copyright=cfg['copyright'], licence=cfg['licence'])
    if sources != {entry['id']: entry['spec']['url'] for entry in state['objects']}:
        raise ValueError('acquisition objects differ from the frozen official source list')
    for entry in state['objects']:
        path = ROOT / entry['spec']['path']
        ref = binding(ROOT, path)
        if entry['state'] != 'downloaded_verified' or (ref['sha256'], ref['bytes']) != (entry['sha256'], entry['bytes']):
            raise ValueError('official original differs from verified retrieval')
        refs.append(ref)
        raw[entry['id']] = (path.read_bytes(), ref, entry['spec']['url'])
    notice = html_text(raw['copyright'][0].decode()).casefold()
    licence = html_text(raw['licence'][0].decode()).casefold()
    if (not all(word in notice for word in ('crown material', 'open government licence', 'unless otherwise indicated'))
            or not all(word in licence for word in ('acknowledge the source', 'third party rights', 'personal data'))):
        raise ValueError('original OGL terms or HSE scope cannot be replayed')
    return raw


def candidate_rows(raw, cfg, db, omitted):
    by_exact = {}
    for name, split in SPLIT_BY_PAGE.items():
        page, origin, url = raw[name]
        if 'Government Licence v3.0' not in page.decode():
            omitted['missing_page_ogl_notice'] += 1
            continue
        narrative, raw_span = text_projection(page)
        for start, end in sections(narrative):
            text = narrative[start:end]
            exact = text_hash(' '.join(normalize(text).split()))
            if exact in by_exact:
                omitted['stable_text_duplicate'] += 1
                continue
            row = dict(chunk_id=digest([VERSION, url, origin['sha256'], start, end]), text=text,
                       source_page=name, source_url=url, source_family=digest(['official-hse-page', url]),
                       source_id='hse-public-procedures', split=split, text_sha256=text_hash(text),
                       projected_sha256=text_hash(narrative), original=origin, raw_body_byte_span=raw_span,
                       char_start=start, char_end=end, jurisdiction='GB/NI procedure where applicable',
                       license='OGL-UK-3.0', license_url=cfg['licence'], source_attribution='Health and Safety Executive',
                       purpose='local_heldout_retrieval_procedure_evidence',
                       scope='regulatory procedure only', current_product_applicability=False,
                       external_teacher_eligible=False, formal_R2_eligible=False)
            reason = near_conflict(db, row)
            if reason:
                omitted[reason] += 1
                continue
            by_exact[exact] = row
            yield row


def build(out, cfg):
    refs = [binding(ROOT, path) for path in (CONFIG, Path(__file__),
          ROOT / 'src/raed_agritrust/govuk_content.py', ROOT / 'src/raed_agritrust/near_duplicate_audit.py')]
    for path in (AUDIT / '_manifest.json', REVIEW / 'manifest.json', GAPS / 'manifest.json'):
        bind_outputs(path, refs)
    raw = acquire_proof(cfg, refs)
    omitted = Counter()
    with closing(sqlite3.connect((AUDIT / '_audit.sqlite').as_uri() + '?mode=ro', uri=True)) as db:
        records = list(candidate_rows(raw, cfg, db, omitted))
    counts = Counter(r['split'] for r in records)
    if any(not counts[split] for split in ('dev', 'test')):
        raise ValueError('both held-out scopes must have original procedure evidence')
    by_query = {r['query']['query_id']: r['query'] for r in rows(REVIEW / 'query-coverage.jsonl')}
    planned = [r for r in rows(GAPS / 'acquisition-queue.jsonl') if r['pesticide_safety']]
    pairs, unmatched = [], []
    for gap in planned:
        query = by_query[gap['query_id']]
        if query_signature(query) != gap['question_sha256'] or query['split'] != gap['split']:
            raise ValueError('frozen query scope differs')
        selection = ANCHORS.get(gap['scenario'])
        hits = [] if not selection else [row for row in records if row['source_page'] == selection[0]
                    and row['split'] == gap['split'] and re.search(selection[1], row['text'], re.I)]
        if not hits:
            unmatched.append(gap['query_id'])
        for hit in hits:
            pairs.append(dict(query_id=gap['query_id'], question_sha256=gap['question_sha256'],
                chunk_id=hit['chunk_id'], split=gap['split'], evidence_role='candidate_procedure_context',
                grade=None, answerability=None, official_qrels_created=False,
                product_and_jurisdiction_required=True))
    with (out / 'candidate-pairs.jsonl').open('w') as stream:
        for pair in pairs:
            stream.write(json.dumps(pair) + '\n')
    for split in counts:
        selected = [r for r in records if r['split'] == split]
        target = out / f'{split}-originals.jsonl'
        with target.open('w') as stream:
            for record in selected:
                document, _ = text_projection(raw[record['source_page']][0])
                if document[record['char_start']:record['char_end']] != record['text']:
                    raise ValueError('official rendered-text coordinate cannot replay')
                stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        index_path = out / f'{split}-index'
        build_sharded_index(target, index_path, corpus_sha256=binding(ROOT, target)['sha256'],
                            n_shards=2, log=lambda value: None)
        index = ShardedBM25Index(index_path)
        try:
            physical = {cid for shard in index._connections()
                        for (cid,) in shard.execute('SELECT chunk_id FROM docs WHERE split=?', (split,))}
            if index.n_docs != counts[split] or physical != {r['chunk_id'] for r in selected}:
                raise ValueError('physical procedure-index membership differs')
        finally:
            index.close()
    report = dict(version=VERSION, at=now(), source_pages=len({r['source_page'] for r in records}),
                  source_passages=counts, procedure_pairs=len(pairs),
                  questions_with_procedure_candidates=len(planned) - len(unmatched),
                  safety_questions=len(planned), unmatched=unmatched, omitted=omitted, hit_at_5=None,
                  actual_product_authorizations_verified=0, official_qrels_created=0)
    atomic_json(out / 'report.json', report)
    sealed = [binding(ROOT, path) for path in sorted(out.rglob('*')) if path.is_file()]
    atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=sealed))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}', args.run_id):
        parser.error('invalid snapshot name')
    cfg = read(CONFIG)
    out = BASE / 'r2-procedure-evidence' / args.run_id
    with lease(ROOT / 'data/interim' / args.run_id / '_publication.lock'):
        if (out / 'manifest.json').is_file():
            bind_outputs(out / 'manifest.json', [])
            report = read(out / 'report.json')
        else:
            out.mkdir(parents=True)
            report = build(out, cfg)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
