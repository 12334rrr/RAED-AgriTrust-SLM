"""Purpose-gated, attributed Wiki prose leaf; other uses remain unknown."""
from collections import Counter
from contextlib import ExitStack,closing
from copy import deepcopy
from html import unescape
import json
from pathlib import Path
import re
import shutil
import sqlite3
from types import SimpleNamespace

from ..acquisition import lease
from ..sources import PURPOSES
from ..data_pipeline import wiki_prose_chunks,wiki_prose_scope,wiki_sections
from ..data_pipeline.contract import digest,file_hash,normalize,seal,text_hash,validate_chunk,validate_record
from ..data_pipeline.inventory import atomic_json,now
from ..data_pipeline.pipeline import final_record
from ..data_pipeline.quality import QualityRules
from ..data_pipeline.store import Store
from .agris_metadata import local,frozen_corpora
from .index_v2 import ShardedBM25Index,build_sharded_index
from .canonical_audit import SelectionGraph
from .ledger_v2 import AutoLedger,build_v2_record,write_v2_ledger
from .protocol import purpose_decision_v2,quality_v2_codes_for_text

VERSION='wiki-selected-prose-release-v3'
LICENSE='https://creativecommons.org/licenses/by-sa/4.0/'
TERMS_URLS={
    'foundation':'https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use',
    'copyrights':'https://en.wikipedia.org/wiki/Wikipedia:Copyrights',
    'deed':LICENSE,'legalcode':LICENSE+'legalcode.en'}


def policy_basis(root,ref):
    path=local(root,ref['path'])
    if file_hash(path)!=ref['sha256']:raise ValueError('Wiki policy evidence manifest changed')
    m=json.loads(path.read_text())
    if m.get('status')!='cached'or {x['role']:x['url']for x in m['records']}!=TERMS_URLS:raise ValueError('complete exact official policy caches required')
    checks={'foundation':('CC BY-SA 4.0','history page','clearly indicate'),
        'copyrights':('non-free','Licensing notice','Share Alike'),
        'deed':('Attribution-ShareAlike 4.0 International',),
        'legalcode':('Attribution-ShareAlike 4.0 International','Licensed Material','indicate if You modified')}
    for item in m['records']:
        p=local(root,item['path'])
        if item['status']!=200 or file_hash(p)!=item['sha256']:raise ValueError('official policy cache missing or changed')
        text=' '.join(unescape(re.sub('<[^>]+>',' ',p.read_text())).split())
        if any(value.casefold()not in text.casefold()for value in checks[item['role']]):raise ValueError('official policy text no longer matches reviewed scope')
    return m


def attribution(row):
    a=row['source_attribution']
    return dict(title=row['title'],authors=[row['language']+' Wikipedia contributors'],source_url=a['canonical_url'],
        revision_url=a['revision_url'],page_id=a['page_id'],revision_id=a['revision_id'],revision_timestamp=a['revision_timestamp'],
        license_url=LICENSE,license_name='CC-BY-SA-4.0',
        changes='Offline source-node text extraction and whole-paragraph packing; no translation or new factual text. Unresolved, quoted, nonprose and risky material excluded. Adapted prose remains CC BY-SA 4.0.',
        history_url=a['canonical_url']+'&action=history',original_license_declarations=a['license_declarations'],
        obligations=['attribution via article/revision/history URLs','retain license and modification notices','CC BY-SA 4.0 for adapted text'],
        advice_scope='Encyclopedia reference, uncalibrated; not professional application or pesticide advice.')


def derived_parent(original,row,snapshot,permission,config_sha,source_id=None):
    p=deepcopy(original);p.update(record_id=row['record_id'],snapshot_id=snapshot,rights=permission)
    p['source_id']=source_id or original['source_id']
    p['content']['text']=row['parsed']['text'];p['metadata']['content_format']='wiki_parsed_prose_with_explicit_exclusions'
    p['metadata']['parser_id']=row['parsed']['parser_version']+';'+wiki_prose_chunks.VERSION
    p['metadata']['wiki_derivation']=dict(original_parent_record_id=row['parent_record_id'],original_parent_ref=row['original_source_ref'],
        original_row_sha256=original['row_sha256'],original_source_id=original['source_id'],original_wikitext_sha256=row['parent_doc_version'],parsed_text_sha256=row['parsed']['text_sha256'],
        parsed_record_id=row['record_id'],config_sha256=config_sha,
        scope='Derived archived parent; index approval only applies to released child spans, not unresolved/excluded intervals.')
    p['upstream_locator']=dict(p['upstream_locator'],original_type=p['upstream_locator']['type'],type='wiki_parsed_prose',
        derived_coordinate_system='frozen_parsed_text_unicode_characters')
    seal(p);validate_record(p);return p


def release(root,config_path,output_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not __debug__:raise RuntimeError('normal Python required for source checks')
    if not config_path.is_relative_to(root)or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',output_id):raise ValueError('private config and safe output ID required')
    cfg=json.loads(config_path.read_text())
    if cfg.get('schema_version')!=VERSION:raise ValueError('unsupported Wiki prose release configuration')
    work=root/'data/interim'/output_id;dest=root/'data/processed/acquisition-release'/output_id
    parentdest=root/'data/quarantine/full-unification'/(output_id+'-parents');manifests=root/'data/manifests'/output_id
    bindings={config_path:file_hash(config_path),Path(__file__).resolve():file_hash(Path(__file__).resolve())}
    for module in (wiki_prose_chunks,wiki_prose_scope,wiki_sections):bindings[Path(module.__file__)]=file_hash(Path(module.__file__))
    for name in ('data_pipeline/quality.py','data_pipeline/contract.py','data_pipeline/pipeline.py','auto_release/canonical_audit.py',
                 'auto_release/ledger_v2.py','auto_release/protocol.py','auto_release/index_v2.py','auto_release/agris_metadata.py'):
        p=root/'src/raed_agritrust'/name;bindings[p]=file_hash(p)
    def check(ref):
        p=local(root,ref['path'])
        if file_hash(p)!=ref['sha256']:raise ValueError('frozen Wiki prose dependency changed')
        if p in bindings and bindings[p]!=ref['sha256']:raise ValueError('conflicting Wiki source binding')
        bindings[p]=ref['sha256'];return p
    def space():
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:raise OSError('Wiki prose release disk reserve')
    with lease(work/'_worker.lock'):
        if dest.exists()or parentdest.exists()or(manifests/'sources.auto-verified.json').exists():raise FileExistsError('immutable Wiki output exists')
        space();terms=policy_basis(root,cfg['terms_evidence']);check(cfg['terms_evidence'])
        for item in terms['records']:check(item)
        source_manifest=check(cfg['input_manifest']);m=json.loads(source_manifest.read_text());parsed_path=check(dict(path=m['database_path'],sha256=m['database_sha256']))
        if m.get('schema_version')!='wiki-structured-parse-release-v1'or m.get('parser_version')!='wiki-structured-plaintext-v2':raise ValueError('reviewed Wiki parsed format required')
        inventory=json.loads(check(cfg['scope_inventory']).read_text())
        if (inventory.get('schema_version')!=wiki_prose_scope.VERSION or inventory.get('status')!='complete'or inventory.get('all_original_parent_fields_rights_quality_and_node_ranges_reverified')is not True
                or inventory['counts']['records']!=m['counts']['parsed_records']or cfg['input_manifest']not in inventory['dependencies']):raise ValueError('complete exact Wiki scope inventory required')
        for ref in inventory['dependencies']:check(ref)
        check(cfg['scope_policy'])
        for ref in m['inputs']:check(ref)
        other_texts,other_families,baselines=frozen_corpora(root,cfg['baseline_corpora'])
        for ref in cfg['baseline_corpora']:check(ref)
        prior=json.loads(check(cfg['prior_release']).read_text())
        if prior.get('release_protocol')!='wiki-selected-prose-release-v2'or prior.get('input_manifest')!=cfg['input_manifest']:raise ValueError('exact prior Wiki prose release required')
        sources=[];verified=[];origin_to_scoped={}
        allowed_sources={'wikimedia-current-enwiki':'https://en.wikipedia.org/','wikimedia-current-zhwiki':'https://zh.wikipedia.org/'}
        rights={p:('yes'if p in ('download','index')else'unknown')for p in PURPOSES}
        manifests.mkdir(parents=True,exist_ok=True)
        for ledger_ref in cfg['source_ledgers']:
            path=check(ledger_ref);baseline=json.loads(path.read_text())
            for original in baseline['records']:
                source=deepcopy(original);source['rights']=rights
                if allowed_sources.get(source['source_id'])!=source['canonical_url']:raise ValueError('unsupported original Wiki source identity')
                raw_sid=source['source_id'];source['source_id']=raw_sid.replace('wikimedia-current-','wikimedia-prose-')+'-'+bindings[config_path][:12]
                if raw_sid in origin_to_scoped:raise ValueError('duplicate original Wiki source')
                origin_to_scoped[raw_sid]=source['source_id'];source['title']+=' selected prose'
                scope='Only released source-exact, nonquoted, resolved narrative spans with article/revision/history attribution, license and modification notices. All adapted text remains CC BY-SA 4.0. Raw media/quoted/unknown/extra-attribution and unsafe material excluded; no professional advice, train, teacher or redistribution grant.'
                source['notes']=scope
                sid=source['source_id'];research=work/('_research-'+sid+'.json');audit=work/('_rights-'+sid+'.json')
                atomic_json(research,dict(source=source,terms_evidence=cfg['terms_evidence'],scope=scope,human_review_performed=False))
                finding=dict(verdict_recheck=rights,license_family='CC-BY-SA',license_version='4.0',attribution_required=True,
                    sharealike=True,noncommercial_only=False,ai_use_ban=False,revocable=False,scope=scope,
                    official_terms=cfg['terms_evidence'],scope_protocol=wiki_prose_chunks.VERSION,
                    conditions=['per-page source/revision/history URLs','whole parent candidate and no additional risk','per-span parser/quote/notice exclusions','per-pack quality recheck','preserve license and changes','frozen family/group and exact-text closure'])
                atomic_json(audit,finding)
                bindings[research]=file_hash(research);bindings[audit]=file_hash(audit)
                record=build_v2_record(source,finding,run_id=output_id,auto_identity='automated-official-source-check:wiki-selected-prose-v3',
                    reviewed_at=cfg['reviewed_at'],valid_until=cfg['valid_until'],audit_rel=str(audit.relative_to(root)),audit_sha256=file_hash(audit),
                    research_rel=str(research.relative_to(root)),research_sha256=file_hash(research),supersede_ref=str(path.relative_to(root))+'#source_id='+raw_sid)
                record['supersedes']=[];verified.append(record)
                sources.append(source)
        if set(origin_to_scoped)!=set(allowed_sources):raise ValueError('both exact frozen Wiki source ledgers required')
        atomic_json(manifests/'sources.researched.json',dict(schema_version='1.0',records=sources))
        write_v2_ledger(root,manifests/'sources.auto-verified.json',verified,run_id=output_id,reviewed_at=cfg['reviewed_at'])
        bindings[manifests/'sources.researched.json']=file_hash(manifests/'sources.researched.json')
        bindings[manifests/'sources.auto-verified.json']=file_hash(manifests/'sources.auto-verified.json')
        ledger=AutoLedger(root,[ref['path']for ref in cfg['source_ledgers']],str((manifests/'sources.researched.json').relative_to(root)),str((manifests/'sources.auto-verified.json').relative_to(root)))
        staging=work/'_release';staging.mkdir();parentstage=work/'_parents';parentstage.mkdir()
        snapshot=digest([cfg['input_manifest'],bindings[config_path],VERSION]);rules=QualityRules(cfg['quality_rules'])
        graph=SelectionGraph();counts=Counter();reasons=Counter();parentdbs={};source_ids=set(origin_to_scoped)
        candidates=work/'_candidate-packs.jsonl';paragraphs_path=work/'_paragraph-decisions.jsonl'
        with ExitStack()as stack:
            parsed=stack.enter_context(closing(sqlite3.connect(parsed_path.as_uri()+'?mode=ro',uri=True)))
            parents=stack.enter_context(closing(sqlite3.connect(parentstage/'state.sqlite')));parents.execute('CREATE TABLE records(rid TEXT PRIMARY KEY,payload BLOB)')
            candidate_writer=stack.enter_context(candidates.open('x',encoding='utf-8'));paragraph_writer=stack.enter_context(paragraphs_path.open('x',encoding='utf-8'))
            for rid,payload in parsed.execute('SELECT id,payload FROM records ORDER BY rowid'):
                row=Store.unpack(payload)
                if row['record_id']!=rid or row['source_id']not in source_ids:raise ValueError('parsed Wiki identity/source mismatch')
                pref=row['original_source_ref'];path=local(root,pref['path'])
                if bindings.get(path)!=pref['sha256']:raise ValueError('unbound original Wiki parent')
                if path not in parentdbs:parentdbs[path]=stack.enter_context(closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)))
                original=parentdbs[path].execute('SELECT payload FROM records WHERE rid=?',(row['parent_record_id'],)).fetchone()
                if original is None:raise ValueError('original Wiki parent absent')
                original=final_record(SimpleNamespace(db=parentdbs[path]),Store.unpack(original[0]))
                if (original['content']['text']!=row['source_text']or original['rights']!=row['rights']or original['quality']!=row['original_quality']
                        or any(original[k]!=row[k]for k in ('doc_id','source_id','source_hash','source_family','split','split_group_id'))):raise ValueError('original Wiki provenance/gates differ')
                scoped_sid=origin_to_scoped[row['source_id']]
                permission=ledger.decisions([scoped_sid]);projection=wiki_prose_chunks.project(row,rules,cfg['packing']);counts['parsed_parents_checked']+=1
                paragraph_writer.write(json.dumps(dict(record_id=rid,decisions=projection['paragraph_decisions']),ensure_ascii=False)+'\n')
                if projection['chunks']:
                    parent=derived_parent(original,row,snapshot,permission,bindings[config_path],scoped_sid);parents.execute('INSERT INTO records VALUES(?,?)',(rid,Store.pack(parent)));counts['derived_parent_records']+=1
                    for chunk in projection['chunks']:
                        validate_chunk(chunk,parent);quality=chunk['projection_quality'];extra=quality_v2_codes_for_text(chunk['text'])
                        key=digest(normalize(chunk['text']))
                        if key in other_texts:extra.append('exact_text_in_other_frozen_corpus')
                        splits=other_families.get(row['source_family'],set())
                        if splits and splits!={row['split']}:extra.append('other_frozen_family_split_conflict')
                        decision=purpose_decision_v2(rights_purposes=permission['purposes'],state=quality['terminal_state'],benchmark=bool(original['metadata'].get('benchmark_group')),
                            risk=int(quality['rule_signals']['high_risk']),split=row['split'],quality_extra=extra)
                        chunk.update(source_id=scoped_sid,snapshot_id=snapshot,quality_decision_ref=digest([quality,decision,cfg['packing'],VERSION]),rights_decision_ref=permission['decision_ref'],
                            license='CC-BY-SA-4.0',license_scope=sources[0]['notes'],source_attribution=attribution(row),upstream_locator=parent['upstream_locator'],
                            human_review_performed=False,evidence_level='encyclopedia_prose_uncalibrated',review_basis=['official_source_checked','exact_parsed_span_checked','source_node_scope_checked','structured_rule_checked'])
                        chunk.update(purpose_review_pending=not decision['index']['eligible'],language=row['language'])
                        graph.add(chunk,output_id);candidate_writer.write(json.dumps(dict(chunk=chunk,decision=decision),ensure_ascii=False)+'\n');counts['projected_packs']+=1
                if counts['parsed_parents_checked']%500==0:
                    parents.commit();space();atomic_json(work/'_status.json',dict(at=now(),status='checking_source_prose',counts=dict(counts)));print('Wiki prose parents',counts['parsed_parents_checked'],flush=True)
            parents.commit()
        if counts['parsed_parents_checked']!=m['counts']['parsed_records']:raise ValueError('incomplete Wiki parent evaluation')
        wanted={entry[1]for entry in graph.expected().values()};ids=set();indexed_parents=set();languages=Counter()
        corpus=staging/'knowledge_corpus.jsonl'
        with candidates.open()as src,corpus.open('x',encoding='utf-8')as out,(staging/'purpose_decisions.jsonl').open('x',encoding='utf-8')as decisions:
            for line in src:
                item=json.loads(line);chunk=item['chunk'];cid=chunk['chunk_id'];decision=item['decision']
                if cid not in wanted:
                    for p in PURPOSES:
                        decision[p]['eligible']=False;decision[p]['reason_codes']=sorted(set(decision[p]['reason_codes']+['not_selected_by_full_frozen_exact_family_group_graph']))
                decisions.write(json.dumps(dict(chunk_id=cid,purposes=decision,human_review_performed=False))+'\n')
                if not decision['index']['eligible']:
                    counts['denied_projected_packs']+=1;reasons.update(decision['index']['reason_codes']);continue
                if cid in ids:raise ValueError('duplicate Wiki indexed chunk ID')
                ids.add(cid);indexed_parents.add(chunk['record_id']);languages[chunk['language']]+=1
                out.write(json.dumps(chunk,ensure_ascii=False)+'\n')
        if not ids:raise ValueError('no purpose/quality/graph-qualified Wiki prose to index')
        space();build_sharded_index(corpus,staging/'index',corpus_sha256=file_hash(corpus),n_shards=cfg['index_shards'])
        index=ShardedBM25Index(staging/'index')
        try:
            actual={cid for db in index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')}
            if actual!=ids:raise ValueError('actual Wiki index member mismatch')
            smoke=[dict(chunk_id=h.chunk_id,score=h.score)for h in index.search('wheat irrigation soil',top_k=5)]
        finally:index.close()
        atomic_json(staging/'indexed_chunk_ids.json',sorted(ids))
        for p,sha in bindings.items():
            if file_hash(p)!=sha:raise ValueError('Wiki source/code/config changed during release: '+str(p.relative_to(root)))
        result=dict(schema_version='acquisition-index-release-v2',release_protocol=VERSION,status='ready',at=now(),output_id=output_id,
            base_run=output_id+'-parents',supersedes=[prior['output_id']],index_eligible_chunks=len(ids),indexed_id_coverage=1.0,
            indexed_parent_records=len(indexed_parents),counts=dict(counts),by_language=dict(languages),quarantine_reason_counts=dict(reasons),
            projected_graph_rows=len(graph.parents),projected_unique_texts=len(graph.canonical),projected_graph_selected=len(wanted),
            source_parent_database=dict(path=str((parentdest/'state.sqlite').relative_to(root)),sha256=file_hash(parentstage/'state.sqlite')),
            corpus_sha256=file_hash(corpus),config_sha256=bindings[config_path],release_module_sha256=bindings[Path(__file__).resolve()],
            input_manifest=cfg['input_manifest'],terms_evidence=cfg['terms_evidence'],baseline_corpora=baselines,
            original_to_scoped_source_ids=origin_to_scoped,original_source_permissions_unchanged=True,
            ledger_sha256=file_hash(manifests/'sources.auto-verified.json'),researched_ledger_sha256=file_hash(manifests/'sources.researched.json'),
            candidate_scope_evidence=dict(path=str(candidates.relative_to(root)),sha256=file_hash(candidates)),
            paragraph_scope_evidence=dict(path=str(paragraphs_path.relative_to(root)),sha256=file_hash(paragraphs_path)),
            dependencies=[dict(path=str(p.relative_to(root)),sha256=sha)for p,sha in bindings.items()],loader_smoke_hits=smoke,
            formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,factual_calibration='not_measured',semantic_duplicate_recall='not_measured',
            scope='Actually indexed, attributed CC BY-SA 4.0 encyclopedia prose leaf. Source-exact selected paragraphs, no overlap; parser/quote/media/nonprose/risk signals excluded under frozen rules. Automatic rule basis, no human/expert verification. Not yet globally merged, independent retrieval quality, factual or formal R1 acceptance. Other purposes remain unknown.')
        atomic_json(staging/'consumption.json',result);dest.parent.mkdir(parents=True,exist_ok=True);parentdest.parent.mkdir(parents=True,exist_ok=True)
        parentstage.rename(parentdest);staging.rename(dest);atomic_json(manifests/'consumption.json',result)
        atomic_json(work/'_status.json',dict(at=now(),status='indexed_leaf_pending_independent_audit',index_eligible_chunks=len(ids),formal_R1=0));return result
