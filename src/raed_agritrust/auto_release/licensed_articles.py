"""Versioned narrative JATS index with exact CC BY/CC0 agreement.

Replaces one prior release of the same normalized batch. No old artifact or
running producer is modified. Permission for other purposes stays unknown.
"""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import re
import shutil
import sqlite3
from types import SimpleNamespace
from urllib.parse import urlsplit, parse_qsl
import xml.etree.ElementTree as ET

from ..acquisition import lease, validate_asset
from ..data_pipeline.contract import digest, file_hash, normalize, validate_chunk
from ..data_pipeline.inventory import atomic_json, now
from ..data_pipeline.jats import read, XLINK
from ..data_pipeline import jats_scope
from ..data_pipeline.pipeline import final_record
from ..data_pipeline.store import Store
from ..sources import PURPOSES
from .agris_metadata import local, frozen_corpora
from .ledger_v2 import AutoLedger, build_v2_record, write_v2_ledger
from .protocol import purpose_decision_v2, quality_v2_codes_for_text
from .index_v2 import ShardedBM25Index, build_sharded_index

VERSIONS = ('2.0', '2.5', '3.0', '4.0')
URLS = {**{'CC-BY-' + v: 'https://creativecommons.org/licenses/by/' + v + '/' for v in VERSIONS},
        'CC0-1.0': 'https://creativecommons.org/publicdomain/zero/1.0/'}


def license_uri(value):
    """Canonicalize only scheme/trailing slash; no NC/ND/SA or ported inference."""
    url = urlsplit(value)
    if (url.scheme not in ('http', 'https') or url.hostname != 'creativecommons.org'
            or url.username or url.password or url.port or url.query or url.fragment):
        return None
    for label, canonical in URLS.items():
        if url.path.rstrip('/') == urlsplit(canonical).path.rstrip('/'):
            return label
    return None


def verified_terms(root, path):
    payload = json.loads(path.read_text())
    if payload['schema_version'] != 'article-open-license-terms-v1':
        raise ValueError('unsupported license terms evidence')
    for label, terms in payload['licenses'].items():
        if label not in URLS:raise ValueError('unreviewed license version')
        for role in ('deed', 'legalcode'):
            ref = terms[role]
            if ref['url'] != URLS[label] + ('legalcode' if role == 'legalcode' else ''):
                raise ValueError('unexpected official license URL')
            if file_hash(local(root, ref['path'])) != ref['sha256']:
                raise ValueError('official license terms cache changed')
    return payload


def article_basis(root, obj, terms):
    path = local(root, obj['path'])
    validate_asset(path, obj, 32 * 2**20)
    refs = obj['rights_evidence_refs']
    if len(refs) != 1 or file_hash(local(root, refs[0])) != obj['metadata_sha256']:
        raise ValueError('metadata evidence changed')
    upstream = json.loads(local(root, refs[0]).read_text())
    code = upstream.get('license_code')
    if (code not in ('CC BY', 'CC0') or code != obj.get('license_name')
            or not upstream.get('is_pmc_openaccess') or upstream.get('is_retracted')):
        raise ValueError('OA/license/retraction metadata does not agree')
    xml_url = urlsplit(upstream.get('xml_url', ''))
    md5 = dict(parse_qsl(xml_url.query)).get('md5')
    if (xml_url.scheme != 's3' or xml_url.netloc != 'pmc-oa-opendata'
            or not re.fullmatch('[a-f0-9]{32}', md5 or '') or obj.get('expected_md5') != md5
            or obj['url'] != 'https://pmc-oa-opendata.s3.amazonaws.com' + xml_url.path):
        raise ValueError('article object is not bound to official metadata checksum/key')
    raw = read(path)
    article = ET.fromstring(raw['original_xml'])
    if article.get('article-type') not in ('research-article', 'review-article', 'brief-report'):
        raise ValueError('article type is not ordinary research/review evidence')
    primary = article.find('./front/article-meta')
    if primary is None:raise ValueError('primary article metadata absent')
    declarations = primary.findall('./permissions/license')
    if len(declarations) != 1 or article.findall('.//permissions/license') != declarations:
        raise ValueError('multiple or secondary permission scopes require separate review')
    node = declarations[0]
    # ALI license_ref text often directly precedes license-p in XML. Keep a
    # separator so a valid URI cannot become ".../4.0/This" when flattened.
    statement = normalize(' '.join(node.itertext()))
    urls = re.findall(r'https?://[^\s<>"\)\]]+', statement)
    urls.extend(n.get(XLINK) for n in node.iter() if n.get(XLINK))
    if (re.search(r'\bdata(?:sets?)?\b',statement,re.I)
            or re.search(r'all rights reserved|non[- ]commercial|no[- ]derivatives?',statement,re.I)):
        raise ValueError('data-only, mixed scope or restrictive statement requires separate review')
    cc_urls = [u.rstrip('.,;') for u in urls if urlsplit(u.rstrip('.,;')).hostname == 'creativecommons.org']
    labels = {license_uri(u) for u in cc_urls}
    if len(labels) != 1 or None in labels:
        raise ValueError('license URI unknown or mixed article/data versions')
    label = next(iter(labels))
    if label not in terms['licenses'] or (code == 'CC BY') != label.startswith('CC-BY-'):
        raise ValueError('exact article license and PMC license family disagree')
    ids = {n.get('pub-id-type'): normalize(''.join(n.itertext())) for n in primary.findall('./article-id')}
    expected = re.fullmatch(r'PMC(\d+)\.\d+\.xml', obj['object_id'])
    if not expected:raise ValueError('invalid PMC object identity')
    for value in [ids.get('pmc'), ids.get('pmcid'), upstream.get('pmcid')]:
        if value and str(value).removeprefix('PMC') != expected[1]:
            raise ValueError('primary PMC identity disagrees with checksum-bound object')
    if ids.get('doi') and upstream.get('doi') and ids['doi'].lower() != upstream['doi'].lower():
        raise ValueError('primary DOI disagrees with metadata')
    title_node = primary.find('./title-group/article-title')
    title = normalize(''.join(title_node.itertext())) if title_node is not None else ''
    authors = []
    for author in primary.findall('./contrib-group/contrib'):
        if author.get('contrib-type') not in (None, 'author'):continue
        name = author.find('name')
        if name is not None:
            text = ' '.join(normalize(''.join(n.itertext())) for key in ('given-names', 'surname') for n in name.findall(key))
        else:text = ' '.join(normalize(''.join(n.itertext())) for n in author.findall('collab'))
        if text:authors.append(text)
    notices = [normalize(''.join(n.itertext())) for n in primary.findall('./permissions/copyright-statement')]
    family, version = ('CC0', '1.0') if label == 'CC0-1.0' else ('CC-BY', label.removeprefix('CC-BY-'))
    return dict(article_sha256=file_hash(path), metadata_sha256=obj['metadata_sha256'],
        metadata_ref=refs[0], license_name=label, license_family=family, license_version=version,
        license_url=URLS[label], license_statement=dict(href=node.get(XLINK), text=statement),
        attribution=dict(title=title, authors=authors, copyright_notices=notices,
            copyright_holders=[normalize(''.join(n.itertext())) for n in primary.findall('./permissions/copyright-holder')],
            copyright_years=[normalize(''.join(n.itertext())) for n in primary.findall('./permissions/copyright-year')],
            source_url='https://pmc.ncbi.nlm.nih.gov/articles/PMC' + expected[1] + '/',
            doi=ids.get('doi'), license_url=URLS[label], license_statement=statement,
            changes='JATS text extraction, Unicode normalization and character-range chunking; no translation. Media, captions and tables excluded.'),
        scope='Original article narrative text only; media/figure/table and unknown secondary permissions excluded',
        terms=terms['licenses'][label],
        verdict={p: ('yes' if p in ('download', 'index') else 'unknown') for p in PURPOSES})


def narrative_codes(row, chunk, risk_pattern, nested_blocks=()):
    codes = quality_v2_codes_for_text(chunk['text'])
    if re.search(risk_pattern, row['content']['text'], re.I):
        codes.append('application_or_pesticide_conditions_not_approved')
    if row['metadata'].get('evidence_class') != 'research_fulltext':
        codes.append('not_research_fulltext')
    for position in row['metadata'].get('source_positions', []):
        excluded = position['kind'] == 'table' or any(part in position['xpath'] for part in ('/fig[', '/graphic[', '/media[', '/caption[', '/supplementary-material['))
        if excluded and min(position['char_end'], chunk['char_end']) > max(position['char_start'], chunk['char_start']):
            codes.append('media_table_or_caption_scope_excluded')
    if jats_scope.overlaps(nested_blocks,chunk['char_start'],chunk['char_end']):
        codes.append('nested_media_block_scope_excluded')
    return sorted(set(codes))


def assert_source_version(row, basis):
    if row['source_hash'] != basis['article_sha256']:
        raise ValueError('reviewed article bytes differ from the normalized source version')


def release(root, base_run, output_id, plan_path, source_ledger, config_path, supersedes):
    root = Path(root).resolve()
    if not all(re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', s) for s in (base_run, output_id, supersedes)):
        raise ValueError('invalid run ID')
    cfg = json.loads(config_path.read_text())
    if cfg['schema_version'] != 'licensed-article-release-v2':raise ValueError('unsupported article release configuration')
    terms = verified_terms(root, local(root, cfg['terms_evidence']))
    interim = root / 'data/interim' / output_id
    with lease(interim / '_worker.lock'):
        implementation_sha=file_hash(Path(__file__))
        scope_module_sha=file_hash(Path(jats_scope.__file__))
        config_sha=file_hash(config_path)
        plan_sha=file_hash(plan_path)
        if not (root / 'data/processed/full-unification' / base_run / 'COMPLETED').exists():
            raise ValueError('complete normalized snapshot is required')
        prior = json.loads(local(root, f'data/manifests/{supersedes}/consumption.json').read_text())
        if prior['base_run'] != base_run:raise ValueError('replacement must use exactly the same base snapshot')
        prior_corpus = local(root, f'data/processed/acquisition-release/{supersedes}/knowledge_corpus.jsonl')
        if file_hash(prior_corpus) != prior['corpus_sha256']:raise ValueError('prior immutable corpus changed')
        prior_ids = {json.loads(line)['chunk_id'] for line in prior_corpus.open()}
        destination = root / 'data/processed/acquisition-release' / output_id
        manifests = root / 'data/manifests' / output_id
        if destination.exists() or (manifests / 'sources.auto-verified.json').exists():
            raise FileExistsError('immutable output already exists')
        if shutil.disk_usage(root).free < cfg['reserve_bytes']:raise OSError('article release disk reserve')
        other_texts, other_families, baselines = frozen_corpora(root, cfg['baseline_corpora'])
        if any(supersedes in Path(ref['path']).parts for ref in baselines):
            raise ValueError('superseded corpus must not also be a duplicate-exclusion baseline')
        db_path = root / 'data/quarantine/full-unification' / base_run / 'state.sqlite'
        input_sha = file_hash(db_path)
        with sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True) as db:
            db.execute('PRAGMA query_only=ON');store = SimpleNamespace(db=db)
            state = dict(db.execute('SELECT key,value FROM meta'))
            if not json.loads(state.get('report_done', 'false')):raise ValueError('snapshot lacks completed report')
            mapped = {}
            for payload, in db.execute('SELECT payload FROM records'):
                row = Store.unpack(payload);mapped[row['upstream_locator']['path']] = row['source_id']
            original = {s['source_id']: s for s in json.loads(local(root, source_ledger).read_text())['records']}
            sources, verified, bases, excluded = [], [], {}, []
            for obj in json.loads(plan_path.read_text())['objects']:
                sid = mapped.get(obj['path'])
                if not sid:continue
                try:basis = article_basis(root, obj, terms)
                except (ValueError, KeyError) as error:
                    excluded.append(dict(object_id=obj['object_id'],reason=str(error)));continue
                if sid in bases:raise ValueError('ambiguous multiple versions of one source')
                source = deepcopy(original[sid]);source['rights'] = basis['verdict']
                research, audit = interim / ('_research-' + sid + '.json'), interim / ('_audit-' + sid + '.json')
                atomic_json(research, dict(source=source,basis=basis,human_review_performed=False))
                finding = dict(verdict_recheck=basis['verdict'],license_family=basis['license_family'],license_version=basis['license_version'],
                    attribution_required=basis['license_family']=='CC-BY',sharealike=False,noncommercial_only=False,ai_use_ban=False,revocable=False,
                    actual_article_sha256=basis['article_sha256'],metadata_sha256=basis['metadata_sha256'],scope=basis['scope'],license_statement=basis['license_statement'],terms=basis['terms'])
                atomic_json(audit,finding)
                verified.append(build_v2_record(source,finding,run_id=output_id,auto_identity='automated-official-source-check:licensed-articles-v2',
                    reviewed_at=terms['reviewed_at'],valid_until=terms['valid_until'],audit_rel=str(audit.relative_to(root)),audit_sha256=file_hash(audit),
                    research_rel=str(research.relative_to(root)),research_sha256=file_hash(research),supersede_ref=source_ledger+'#source_id='+sid))
                sources.append(source);bases[sid]=basis
            manifests.mkdir(parents=True,exist_ok=True)
            atomic_json(manifests/'sources.researched.json',dict(schema_version='1.0',records=sources))
            write_v2_ledger(root,manifests/'sources.auto-verified.json',verified,run_id=output_id,reviewed_at=terms['reviewed_at'])
            ledger=AutoLedger(root,[source_ledger],str((manifests/'sources.researched.json').relative_to(root)),str((manifests/'sources.auto-verified.json').relative_to(root)))
            @lru_cache(maxsize=256)
            def parent(rid):
                raw=db.execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()
                return final_record(store,Store.unpack(raw[0]))
            scope_counts=Counter();scope_sources={}
            @lru_cache(maxsize=256)
            def nested_scope(rid):
                row=parent(rid);basis=bases.get(row.get('source_id'))
                if basis is None:return []
                assert_source_version(row,basis)
                path=local(root,row['upstream_locator']['path'])
                if file_hash(path)!=basis['article_sha256']:raise ValueError('JATS scope source changed')
                article=ET.fromstring(read(path)['original_xml'])
                blocks=jats_scope.excluded_blocks(article,row['content']['text'],row['metadata']['source_positions'])
                scope_sources[str(path.relative_to(root))]=basis['article_sha256']
                scope_counts['parent_checks']+=1;scope_counts['excluded_flattened_blocks']+=len(blocks)
                return blocks
            staging=interim/'_release';staging.mkdir();corpus=staging/'knowledge_corpus.jsonl'
            ids=set();reasons=Counter();by_license=Counter();denied=0
            with corpus.open('w',encoding='utf-8',newline='\n') as writer,(staging/'purpose_decisions.jsonl').open('w',encoding='utf-8',newline='\n') as decisions:
                for payload, in db.execute('SELECT payload FROM chunks'):
                    chunk=json.loads(payload);row=parent(chunk['record_id']);validate_chunk(chunk,row)
                    if row.get('source_id') in bases:assert_source_version(row,bases[row['source_id']])
                    permission=ledger.decisions([row['source_id']] if row.get('source_id') else [])
                    extra=narrative_codes(row,chunk,cfg['additional_risk_pattern'],nested_scope(chunk['record_id']))
                    if digest(normalize(chunk['text'])) in other_texts:extra.append('exact_text_in_other_frozen_corpus')
                    splits=other_families.get(row['source_family'],set())
                    if splits and splits!={row['split']}:extra.append('other_frozen_family_split_conflict')
                    verdict=purpose_decision_v2(rights_purposes=permission['purposes'],state=row['quality']['terminal_state'],
                        benchmark=row['metadata']['benchmark_group'],risk=int(row['quality']['rule_signals']['high_risk']),split=row['split'],quality_extra=extra)
                    decisions.write(json.dumps(dict(chunk_id=chunk['chunk_id'],purposes=verdict,rights_ref=permission['decision_ref'],scope_checks=extra,human_review_performed=False))+'\n')
                    if verdict['index']['eligible']:
                        basis=bases[row['source_id']]
                        if chunk['chunk_id'] in ids:raise ValueError('duplicate accepted chunk ID')
                        ids.add(chunk['chunk_id']);by_license[basis['license_name']]+=1
                        writer.write(json.dumps({**chunk,'source_hash':row['source_hash'],'upstream_locator':row['upstream_locator'],
                            'rights_decision_ref':permission['decision_ref'],'license':basis['license_name'],'license_scope':basis['scope'],
                            'source_attribution':basis['attribution'],'review_basis':['official_source_checked','exact_span_checked','structured_rule_checked','nested_jats_scope_checked'],
                            'human_review_performed':False,'evidence_level':'research_fulltext_uncalibrated'},ensure_ascii=False)+'\n')
                    else:denied+=1;reasons.update(verdict['index']['reason_codes'])
            result=dict(schema_version='acquisition-index-release-v2',at=now(),base_run=base_run,output_id=output_id,status='partial_ready' if ids else 'no_usable_data',
                scope='Narrative research text only; no tables/media, unsafe application advice or teacher/training grant',supersedes=[supersedes],
                prior_corpus_sha256=prior['corpus_sha256'],retained_vs_prior=len(ids&prior_ids),newly_indexed_vs_prior=len(ids-prior_ids),removed_vs_prior=len(prior_ids-ids),
                index_eligible_chunks=len(ids),index_quarantined_chunks=denied,by_license=dict(by_license),quarantine_reason_counts=dict(reasons),
                rights_quarantined_objects=excluded,approved_article_sources=len(bases),baseline_corpora=baselines,
                input_database_sha256=input_sha,plan_sha256=plan_sha,config_sha256=config_sha,release_module_sha256=implementation_sha,
                ledger_sha256=file_hash(manifests/'sources.auto-verified.json'),terms_evidence_sha256=file_hash(local(root,cfg['terms_evidence'])),
                corpus_sha256=file_hash(corpus),formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,
                expert_calibration='not_measured',near_duplicate_recall='not_measured',cross_snapshot_metrics=json.loads(state.get('cross_snapshot_metrics','null')))
            scope_bindings=interim/'_nested-scope-source-bindings.json'
            atomic_json(scope_bindings,[dict(path=path,sha256=sha)for path,sha in scope_sources.items()])
            result['nested_jats_scope']=dict(protocol_version=jats_scope.VERSION,module_sha256=scope_module_sha,
                counts=dict(scope_counts),unique_source_files=len(scope_sources),source_bindings_path=str(scope_bindings.relative_to(root)),source_bindings_sha256=file_hash(scope_bindings))
            atomic_json(staging/'indexed_chunk_ids.json',sorted(ids))
            if ids:
                build_sharded_index(corpus,staging/'index',n_shards=cfg['index_shards'],corpus_sha256=result['corpus_sha256'])
                index=ShardedBM25Index(staging/'index')
                try:
                    actual={cid for c in index._connections() for cid, in c.execute('SELECT chunk_id FROM docs')}
                    if actual!=ids:raise ValueError('actual index differs from accepted IDs')
                    result['indexed_id_coverage']=1.0
                    result['loader_smoke_hits']=[dict(chunk_id=h.chunk_id,score=h.score) for h in index.search('wheat irrigation soil yield',top_k=5)]
                finally:index.close()
            if (file_hash(db_path)!=input_sha or file_hash(Path(__file__))!=implementation_sha
                    or file_hash(config_path)!=config_sha or file_hash(plan_path)!=plan_sha
                    or file_hash(Path(jats_scope.__file__))!=scope_module_sha):
                raise ValueError('frozen input/implementation/config changed during release')
            for path,sha in scope_sources.items():
                if file_hash(local(root,path))!=sha:raise ValueError('JATS scope source changed during release')
            atomic_json(staging/'consumption.json',result);destination.parent.mkdir(parents=True,exist_ok=True);staging.rename(destination)
            atomic_json(manifests/'consumption.json',result);return result
