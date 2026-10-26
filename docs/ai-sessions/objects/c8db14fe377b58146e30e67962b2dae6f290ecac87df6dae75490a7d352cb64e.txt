"""Versioned, metadata-only AGRIS abstract release under ADR-0007.

No linked full text, training, teacher calls or expert approval is inferred.
Frozen v1 data is read only. Record exceptions can only restrict package scope.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import sqlite3
from types import SimpleNamespace

from ..acquisition import lease
from ..data_pipeline.contract import digest, file_hash, normalize, validate_chunk
from ..data_pipeline.inventory import atomic_json, now
from ..data_pipeline.pipeline import final_record
from ..data_pipeline.store import Store
from ..sources import PURPOSES
from .index_v2 import build_sharded_index, ShardedBM25Index
from .ledger_v2 import AutoLedger, build_v2_record, write_v2_ledger
from .protocol import purpose_decision_v2, quality_v2_codes_for_text

EN_FUNCTION = set('the and of to in with for was were is are by that from as this these which an on'.split())
NOTICE = re.compile(r'copyright|©|all rights reserved|版权所有|保留.{0,8}权利', re.I)


def local(root, relative):
    path = root / relative
    if (Path(relative).is_absolute() or '..' in Path(relative).parts or path.is_symlink()
            or not path.resolve().is_relative_to(root.resolve())):
        raise ValueError('evidence must remain inside the private workspace')
    return path


def metadata_header(header):
    licenses = header.get('license', [])
    return (Counter(licenses) == Counter(['CC-BY-4.0', 'https://creativecommons.org/licenses/by/4.0/'])
            and any('metadata in this dataset can be freely reused' in r.lower()
                    for r in header.get('rights', [])))


def abstract_codes(row, chunk, packages, rules):
    """Return restrictive record/span reasons, independent of source-level yes."""
    codes = []
    meta, locator = row['metadata'], row['upstream_locator']
    binding = packages.get(locator['path'])
    if (locator.get('type') != 'agris' or not binding
            or binding['sha256'] != row['source_hash']):
        codes.append('package_version_not_reviewed')
    if not metadata_header(meta.get('dataset_header', {})):
        codes.append('metadata_header_scope_not_supported')
    licenses = meta.get('dataset_header', {}).get('license', [])
    declarations = meta.get('license_declarations', [])
    if not licenses or declarations[-len(licenses):] != licenses:
        codes.append('record_license_provenance_unresolved')
        own = declarations
    else:
        own = declarations[:-len(licenses)]
    if any(r not in rules['compatible_record_licenses'] for r in own):
        codes.append('record_rights_exception_or_unknown')
    abstracts = meta.get('abstracts', [])
    if row['record_type'] != 'document' or not abstracts or meta.get('evidence_class') != 'research_abstract':
        return sorted(set(codes + ['bibliographic_metadata_not_knowledge']))
    titles = meta.get('titles', [])
    title = titles[0]['text'] if titles else ''
    fields = ([title] if title else []) + [a['text'] for a in abstracts]
    if normalize('\n\n'.join(fields)) != row['content']['text']:
        return sorted(set(codes + ['abstract_field_mapping_mismatch']))
    # Rebuild exactly the same normalized field boundaries. No substring search
    # that could map an abstract to a repeated title or a different language.
    normalized = [normalize(t) for t in fields]
    if '\n\n'.join(normalized) != row['content']['text']:
        return sorted(set(codes + ['abstract_field_boundary_mapping_unresolved']))
    cursor, spans = 0, []
    for ordinal, text in enumerate(normalized):
        if ordinal >= bool(title):
            spans.append((cursor, cursor + len(text), text))
        cursor += len(text) + 2
    lang = meta.get('language')
    substantial = []
    for start, end, text in spans:
        if NOTICE.search(text):
            codes.append('abstract_rights_notice_requires_scope_check')
        words = re.findall(r'[A-Za-z]+', text.lower())
        chinese = len(re.findall(r'[\u4e00-\u9fff]', text))
        if lang == 'en':
            valid = (len(text) >= rules['minimum_english_abstract_chars']
                     and len(words) >= rules['minimum_english_words']
                     and len(EN_FUNCTION.intersection(words)) >= rules['minimum_english_function_words']
                     and sum(len(w) for w in words) >= .5 * len(text))
        elif lang == 'zh':
            valid = (chinese >= rules['minimum_chinese_characters']
                     and not re.search(r'[\u3040-\u30ff\uac00-\ud7af]', text))
        else:
            valid = False
        if valid:
            substantial.append((start, end))
        elif min(chunk['char_end'], end) > max(chunk['char_start'], start):
            codes.append('chunk_contains_unvalidated_abstract_field')
    if not substantial:
        codes.append('substantive_supported_abstract_not_demonstrated')
    elif not any(min(chunk['char_end'], end) - max(chunk['char_start'], start)
                 >= rules['minimum_chunk_abstract_overlap_chars'] for start, end in substantial):
        codes.append('chunk_has_insufficient_abstract_context')
    if re.search(rules['additional_high_risk_pattern'], row['content']['text'], re.I):
        codes.append('pesticide_or_application_context_not_approved')
    return sorted(set(codes))


def package_evidence(root, evidence_path, selected_paths):
    evidence = json.loads(evidence_path.read_text())
    audit_path = local(root, evidence['header_audit_ref'])
    if file_hash(audit_path) != evidence['header_audit_sha256']:
        raise ValueError('header audit changed')
    audits = {r['path']: r for r in json.loads(audit_path.read_text())}
    bindings = {r['path']: r for r in evidence['source_bindings']}
    packages = {}
    for path in selected_paths:
        if path not in bindings or path not in audits:
            raise ValueError('selected package lacks versioned metadata-scope evidence')
        row, audit = bindings[path], audits[path]
        raw = local(root, path)
        header = {}
        for key, values in audit['header'].items():
            header.setdefault(key.split('}')[-1], []).extend(values)
        if (audit['sha256'] != row['sha256'] or not audit['ccby4_metadata_header']
                or audit['root'] != '{http://purl.org/dc/dcmitype/}Dataset'
                or not metadata_header(header)
                or raw.stat().st_size != row['bytes'] or file_hash(raw) != row['sha256']):
            raise ValueError('raw package and scope evidence differ')
        packages[path] = row
    # Official snapshots must still resolve to the bytes used for source scope.
    official = {
        'agris_ods_page': 'https://www.fao.org/agris/agris-ods',
        'agris_ccby4_announcement': 'https://aims.fao.org/index.php/news/fao-releases-agris-open-data-set-enhance-global-access-agricultural-knowledge'}
    sources = {s['id']: s for s in evidence['source_evidence']}
    if not official.keys() <= sources.keys():
        raise ValueError('official metadata license snapshots are required')
    for name, url in official.items():
        source = sources[name]
        cached = local(root, 'data/interim/global-normalization-20261025-01/_' + source['id'] + '.response')
        if (source['url'] != url or file_hash(cached) != source['sha256']
                or not re.search(r'CC[ -]BY[ -]4\.0', cached.read_text(), re.I)):
            raise ValueError('official metadata-license snapshot changed')
    return packages


def frozen_corpora(root, references):
    """Exact text and observed family/split constraints; never semantic recall."""
    texts, families, report = set(), {}, []
    for ref in references:
        path = local(root, ref['path'])
        if file_hash(path) != ref['sha256']:
            raise ValueError('prior frozen corpus changed')
        count, without_family = 0, 0
        with path.open() as handle:
            for line in handle:
                row = json.loads(line); count += 1
                texts.add(digest(normalize(row['text'])))
                if row.get('source_family'):
                    families.setdefault(row['source_family'], set()).add(row['split'])
                else:
                    without_family += 1
        if file_hash(path) != ref['sha256']:
            raise ValueError('prior frozen corpus changed during read')
        report.append(dict(ref, rows=count, rows_without_family=without_family))
    return texts, families, report


def release(root, base_run, output_id, config_path):
    root = Path(root).resolve()
    if not all(re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', s) for s in (base_run, output_id)):
        raise ValueError('invalid run ID')
    cfg = json.loads(config_path.read_text())
    if cfg['schema_version'] != 'agris-metadata-index-release-v1' or not 1 <= cfg['index_shards'] <= 64:
        raise ValueError('unsupported release configuration')
    interim = root / 'data/interim' / output_id
    with lease(interim / '_worker.lock'):
        completed = root / 'data/processed/full-unification' / base_run / 'COMPLETED'
        if not completed.exists():
            raise ValueError('complete normalization is required before release')
        out = root / 'data/processed/acquisition-release' / output_id
        manifest = root / 'data/manifests' / output_id
        if out.exists() or (manifest / 'sources.auto-verified.json').exists():
            raise FileExistsError('release is immutable; use a new output ID')
        if shutil.disk_usage(root).free < cfg['reserve_bytes']:
            raise OSError('release disk reserve boundary')
        db_path = root / 'data/quarantine/full-unification' / base_run / 'state.sqlite'
        db_hash = file_hash(db_path)
        with sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True) as db:
            db.execute('PRAGMA query_only=ON')
            meta = dict(db.execute('SELECT key,value FROM meta'))
            if not json.loads(meta.get('report_done', 'false')):
                raise ValueError('completed marker lacks successful report stage')
            frozen_cfg = json.loads(meta['config'])
            selected = frozen_cfg['inputs']['selected_paths']
            packages = package_evidence(root, local(root, cfg['scope_evidence']), selected)
            prior_texts, prior_families, corpus_bindings = frozen_corpora(root, cfg.get('baseline_corpora', []))
            original = json.loads(local(root, cfg['source_ledger']).read_text())['records']
            if len(original) != 1:
                raise ValueError('AGRIS source ledger must have exactly one scoped source')
            source = deepcopy(original[0])
            source['canonical_url'] = 'https://www.fao.org/agris/agris-ods'
            source['rights'] = {p: ('yes' if p in ('download', 'index') else 'unknown') for p in PURPOSES}
            source['notes'] = 'Only hash-bound dc:title/description metadata; record exceptions restrict scope. No linked full text.'
            research = interim / '_source-research.json'
            audit = interim / '_source-scope-audit.json'
            atomic_json(research, dict(source=source, scope_evidence_sha256=file_hash(local(root, cfg['scope_evidence'])), packages=packages))
            finding = dict(verdict_recheck=source['rights'], license_family='CC-BY', license_version='4.0',
                           attribution_required=True, sharealike=False, noncommercial_only=False,
                           ai_use_ban=False, revocable=False, packages=packages,
                           scope='dc:title and dc:description metadata; no linked publication full text')
            atomic_json(audit, finding)
            manifest.mkdir(parents=True, exist_ok=True)
            atomic_json(manifest / 'sources.researched.json', dict(schema_version='1.0', records=[source]))
            record = build_v2_record(source, finding, run_id=output_id,
                auto_identity='automated-official-source-check:agris-metadata-v1',
                reviewed_at=cfg['reviewed_at'], valid_until=cfg['valid_until'],
                audit_rel=str(audit.relative_to(root)), audit_sha256=file_hash(audit),
                research_rel=str(research.relative_to(root)), research_sha256=file_hash(research),
                supersede_ref=cfg['source_ledger'] + '#source_id=' + source['source_id'])
            write_v2_ledger(root, manifest / 'sources.auto-verified.json', [record],
                            run_id=output_id, reviewed_at=cfg['reviewed_at'])
            ledger = AutoLedger(root, [cfg['source_ledger']], str((manifest / 'sources.researched.json').relative_to(root)),
                                str((manifest / 'sources.auto-verified.json').relative_to(root)))
            staging = interim / '_release'
            staging.mkdir()  # no reuse of a failed partial result
            corpus, decisions = staging / 'knowledge_corpus.jsonl', staging / 'purpose_decisions.jsonl'
            ids, reasons, accepted, quarantined = set(), Counter(), 0, 0
            with corpus.open('w', encoding='utf-8', newline='\n') as writer, decisions.open('w', encoding='utf-8', newline='\n') as audit_writer:
                for payload, in db.execute('SELECT payload FROM chunks'):
                    chunk = json.loads(payload)
                    raw = db.execute('SELECT payload FROM records WHERE rid=?', (chunk['record_id'],)).fetchone()
                    row = final_record(SimpleNamespace(db=db), Store.unpack(raw[0]))
                    validate_chunk(chunk, row)
                    extra = abstract_codes(row, chunk, packages, cfg['rules'])
                    if digest(normalize(chunk['text'])) in prior_texts:
                        extra.append('exact_text_in_prior_frozen_corpus')
                    splits = prior_families.get(row['source_family'], set())
                    if splits and splits != {row['split']}:
                        extra.append('prior_frozen_family_split_conflict')
                    permission = ledger.decisions([row['source_id']] if row.get('source_id') else [])
                    verdict = purpose_decision_v2(rights_purposes=permission['purposes'],
                        state=row['quality']['terminal_state'], benchmark=row['metadata']['benchmark_group'],
                        risk=int(row['quality']['rule_signals']['high_risk']), split=row['split'],
                        quality_extra=quality_v2_codes_for_text(chunk['text']) + extra)
                    audit_writer.write(json.dumps(dict(chunk_id=chunk['chunk_id'], purposes=verdict,
                        rights_ref=permission['decision_ref'], scope_checks=extra, human_review_performed=False)) + '\n')
                    if verdict['index']['eligible']:
                        if chunk['chunk_id'] in ids:
                            raise ValueError('duplicate index ID')
                        ids.add(chunk['chunk_id']); accepted += 1
                        writer.write(json.dumps({**chunk, 'rights_decision_ref': permission['decision_ref'],
                            'source_hash': row['source_hash'], 'upstream_locator': row['upstream_locator'],
                            'source_attribution': dict(publisher=row['metadata']['publisher'], creators=row['metadata']['creators'],
                                                       identifiers=row['metadata']['identifiers'], title=row['content']['title']),
                            'license': 'CC-BY-4.0', 'license_scope': 'AGRIS title/description metadata only',
                            'review_basis': ['official_source_checked', 'exact_span_checked', 'structured_rule_checked'],
                            'evidence_level': 'research_abstract_uncalibrated', 'human_review_performed': False}, ensure_ascii=False) + '\n')
                    else:
                        quarantined += 1; reasons.update(verdict['index']['reason_codes'])
            result = dict(schema_version='agris-metadata-index-release-v1', at=now(), base_run=base_run,
                output_id=output_id, status='partial_ready' if accepted else 'no_usable_data',
                scope='Versioned AGRIS descriptive metadata only; not publication full text or operational pesticide advice',
                input_packages=len(packages), input_database_sha256=db_hash, config_sha256=file_hash(config_path),
                release_module_sha256=file_hash(Path(__file__)), baseline_corpora=corpus_bindings,
                index_eligible_chunks=accepted, index_quarantined_chunks=quarantined,
                quarantine_reason_counts=dict(reasons), corpus_sha256=file_hash(corpus),
                record_states=dict(db.execute('SELECT state,COUNT(*) FROM records GROUP BY state')),
                formal_R1=0, formal_R3=0, formal_R4=0, distillation_generated=0, train=0,
                expert_calibration='not_measured', near_duplicate_recall='not_measured',
                cross_snapshot_metrics=json.loads(meta.get('cross_snapshot_metrics', 'null')))
            atomic_json(staging / 'indexed_chunk_ids.json', sorted(ids))
            if accepted:
                build_sharded_index(corpus, staging / 'index', n_shards=cfg['index_shards'], corpus_sha256=result['corpus_sha256'])
                index = ShardedBM25Index(staging / 'index')
                try:
                    indexed = {cid for c in index._connections() for cid, in c.execute('SELECT chunk_id FROM docs')}
                    if indexed != ids:
                        raise ValueError('actual index IDs do not equal all accepted IDs')
                    result['indexed_id_coverage'] = 1.0
                    result['loader_smoke_hits'] = [dict(chunk_id=h.chunk_id, score=h.score) for h in index.search('wheat irrigation yield', top_k=5)]
                finally:
                    index.close()
            if file_hash(db_path) != db_hash:
                raise ValueError('frozen input changed during release')
            atomic_json(staging / 'consumption.json', result)
            out.parent.mkdir(parents=True, exist_ok=True)
            staging.rename(out)
            atomic_json(manifest / 'consumption.json', result)
            return result
