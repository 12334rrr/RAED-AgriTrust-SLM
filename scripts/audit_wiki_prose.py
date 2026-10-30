"""Replay Wiki scope protocol and independently check source/parent/index sets.

Rule replay uses the frozen rule modules; this is not an independent factual,
linguistic or legal calibration. Graph closure uses a separate text-key graph.
"""
import argparse
from collections import Counter
from contextlib import ExitStack,closing
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import re
import sqlite3
import sys
from types import SimpleNamespace
import unicodedata

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.agris_metadata import local,frozen_corpora
from raed_agritrust.auto_release.index_v2 import ShardedBM25Index
from raed_agritrust.auto_release.ledger_v2 import AutoLedger
from raed_agritrust.auto_release.protocol import purpose_decision_v2,quality_v2_codes_for_text
from raed_agritrust.auto_release.wiki_prose import policy_basis,VERSION,LICENSE
from raed_agritrust.data_pipeline.contract import digest,file_hash,normalize,seal,text_hash,validate_record,validate_chunk
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.data_pipeline.pipeline import final_record
from raed_agritrust.data_pipeline.quality import QualityRules
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.data_pipeline.wiki_prose_chunks import project,VERSION as PACK_VERSION
from raed_agritrust.sources import PURPOSES
from raed_agritrust.text import CjkBigramTokenizer


def audit(root,config,run,output):
    if not __debug__:raise RuntimeError('normal Python required')
    root=root.resolve();config=config.resolve();output=output.resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run)or not config.is_relative_to(root)or not output.is_relative_to(root/'docs/research'):raise ValueError('safe private config/output required')
    if output.exists():raise FileExistsError('immutable Wiki audit exists')
    bindings={Path(__file__).resolve():file_hash(Path(__file__).resolve())}
    def check(ref):
        p=local(root,ref['path']);assert file_hash(p)==ref['sha256']
        assert p not in bindings or bindings[p]==ref['sha256'];bindings[p]=ref['sha256'];return p
    mp=root/'data/manifests'/run/'consumption.json';m=json.loads(mp.read_text());msha=file_hash(mp);base=root/'data/processed/acquisition-release'/run
    assert m['release_protocol']==VERSION and m['output_id']==run and m['indexed_id_coverage']==1.0
    assert file_hash(base/'consumption.json')==msha and file_hash(config)==m['config_sha256'];cfg=json.loads(config.read_text())
    bindings[mp]=msha;bindings[config]=file_hash(config)
    for ref in m['dependencies']:check(ref)
    prior=json.loads(check(cfg['prior_release']).read_text())
    assert prior['release_protocol']=='wiki-selected-prose-release-v2' and m['supersedes']==[prior['output_id']]
    policy_basis(root,cfg['terms_evidence'])
    source_m=json.loads(check(cfg['input_manifest']).read_text());parsed_path=check(dict(path=source_m['database_path'],sha256=source_m['database_sha256']))
    parentpath=check(m['source_parent_database']);corpus=check(dict(path=str((base/'knowledge_corpus.jsonl').relative_to(root)),sha256=m['corpus_sha256']))
    ledger=AutoLedger(root,[ref['path']for ref in cfg['source_ledgers']],str((root/'data/manifests'/run/'sources.researched.json').relative_to(root)),str((root/'data/manifests'/run/'sources.auto-verified.json').relative_to(root)))
    source_map=m['original_to_scoped_source_ids'];reverse={v:k for k,v in source_map.items()}
    assert len(reverse)==2 and m['original_source_permissions_unchanged']is True
    for raw_sid,scoped in source_map.items():
        assert scoped==raw_sid.replace('wikimedia-current-','wikimedia-prose-')+'-'+m['config_sha256'][:12]
        assert ledger.decisions([raw_sid])['purposes']['index']['eligible']is False
        perm=ledger.decisions([scoped]);assert perm['purposes']['index']['eligible']is True
        record=ledger.effective_record(scoped);assert record['human_review_performed']is False and record['license_family']=='CC-BY-SA'and record['license_version']=='4.0'
        assert all(record['rights'][p]=='unknown'and not perm['purposes'][p]['eligible']for p in ('train','distill','redistribute','external_teacher'))
    other_texts,other_families,_=frozen_corpora(root,cfg['baseline_corpora']);rules=QualityRules(cfg['quality_rules'])
    expected_bases=Counter();base_keys=None;original_dbs={};raws={};observed=Counter();expected_parent_ids=set()
    with ExitStack()as stack:
        parsed=stack.enter_context(closing(sqlite3.connect(parsed_path.as_uri()+'?mode=ro',uri=True)))
        parents=stack.enter_context(closing(sqlite3.connect(parentpath.as_uri()+'?mode=ro',uri=True)))
        @lru_cache(maxsize=64)
        def get(rid):
            row=Store.unpack(parsed.execute('SELECT payload FROM records WHERE id=?',(rid,)).fetchone()[0]);assert row['record_id']==rid
            path=check(row['original_source_ref'])if local(root,row['original_source_ref']['path'])not in original_dbs else local(root,row['original_source_ref']['path'])
            assert bindings[path]==row['original_source_ref']['sha256']
            if path not in original_dbs:original_dbs[path]=stack.enter_context(closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)))
            original=final_record(SimpleNamespace(db=original_dbs[path]),Store.unpack(original_dbs[path].execute('SELECT payload FROM records WHERE rid=?',(row['parent_record_id'],)).fetchone()[0]))
            assert original['content']['text']==row['source_text']and original['quality']==row['original_quality']and original['rights']==row['rights']
            assert all(original[k]==row[k]for k in ('doc_id','source_id','source_hash','source_family','split','split_group_id'))
            raw=local(root,original['upstream_locator']['path']);assert raw not in raws or raws[raw]==original['source_hash'];raws[raw]=original['source_hash']
            return row,original
        for rid, in parsed.execute('SELECT id FROM records ORDER BY rowid'):
            row,original=get(rid);projection=project(row,rules,cfg['packing']);observed['parsed_parents_checked']+=1
            if projection['chunks']:
                expected_parent_ids.add(rid);observed['derived_parent_records']+=1
                actual=Store.unpack(parents.execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()[0]);validate_record(actual)
                expected=deepcopy(original);expected.update(record_id=rid,snapshot_id=digest([cfg['input_manifest'],m['config_sha256'],VERSION]),rights=ledger.decisions([source_map[row['source_id']]]),source_id=source_map[row['source_id']])
                expected['content']['text']=row['parsed']['text'];expected['metadata'].update(content_format='wiki_parsed_prose_with_explicit_exclusions',parser_id=row['parsed']['parser_version']+';'+PACK_VERSION)
                expected['metadata']['wiki_derivation']=dict(original_parent_record_id=row['parent_record_id'],original_parent_ref=row['original_source_ref'],original_row_sha256=original['row_sha256'],original_source_id=original['source_id'],
                    original_wikitext_sha256=row['parent_doc_version'],parsed_text_sha256=row['parsed']['text_sha256'],parsed_record_id=rid,config_sha256=m['config_sha256'],
                    scope='Derived archived parent; index approval only applies to released child spans, not unresolved/excluded intervals.')
                expected['upstream_locator']=dict(expected['upstream_locator'],original_type=expected['upstream_locator']['type'],type='wiki_parsed_prose',derived_coordinate_system='frozen_parsed_text_unicode_characters')
                seal(expected);assert expected==actual
            for chunk in projection['chunks']:
                if base_keys is None:base_keys=tuple(chunk)
                assert set(base_keys)==set(chunk);expected_bases[(chunk['chunk_id'],digest(chunk))]+=1;observed['projected_packs']+=1
            if observed['parsed_parents_checked']%500==0:print('Wiki original/projection parents',observed['parsed_parents_checked'],flush=True)
        assert observed['parsed_parents_checked']==source_m['counts']['parsed_records']and observed['projected_packs']==m['projected_graph_rows']
        assert {rid for rid, in parents.execute('SELECT rid FROM records')}==expected_parent_ids
        candidate_path=check(m['candidate_scope_evidence']);expected_rows={};candidate_order=[]
        graph_parent={};weight={};bits={};owners={};canonical={};predecisions={}
        def find(key):
            while graph_parent[key]!=key:graph_parent[key]=graph_parent[graph_parent[key]];key=graph_parent[key]
            return key
        def join(a,b):
            a,b=find(a),find(b)
            if a==b:return
            if weight[a]<weight[b]:a,b=b,a
            graph_parent[b]=a;weight[a]+=weight[b];bits[a]|=bits[b]
        with candidate_path.open()as src:
            for line in src:
                item=json.loads(line);chunk=item['chunk'];cid=chunk['chunk_id'];row,original=get(chunk['record_id'])
                base_chunk={key:chunk[key]for key in base_keys};base_chunk['source_id']=reverse[chunk['source_id']];base_chunk['purpose_review_pending']=True
                signature=(cid,digest(base_chunk));assert expected_bases[signature]>0;expected_bases[signature]-=1
                parent=Store.unpack(parents.execute('SELECT payload FROM records WHERE rid=?',(chunk['record_id'],)).fetchone()[0]);validate_chunk(chunk,parent)
                assert chunk['source_id']==source_map[row['source_id']]and chunk['source_hash']==original['source_hash']and chunk['snapshot_id']==parent['snapshot_id']
                assert chunk['upstream_locator']==parent['upstream_locator']and chunk['human_review_performed']is False
                assert chunk['license']=='CC-BY-SA-4.0'and chunk['evidence_level']=='encyclopedia_prose_uncalibrated'
                a=chunk['source_attribution'];old=row['source_attribution']
                assert a['source_url']==old['canonical_url']and a['revision_url']==old['revision_url']and a['history_url']==old['canonical_url']+'&action=history'
                assert a['page_id']==old['page_id']and a['revision_id']==old['revision_id']and a['revision_timestamp']==old['revision_timestamp']
                assert a['license_url']==LICENSE and a['license_name']=='CC-BY-SA-4.0'and 'remains CC BY-SA 4.0'in a['changes']and len(a['obligations'])==3
                perm=ledger.decisions([chunk['source_id']]);assert chunk['rights_decision_ref']==perm['decision_ref']
                extra=quality_v2_codes_for_text(chunk['text']);key=digest(normalize(chunk['text']))
                if key in other_texts:extra.append('exact_text_in_other_frozen_corpus')
                splits=other_families.get(row['source_family'],set())
                if splits and splits!={row['split']}:extra.append('other_frozen_family_split_conflict')
                quality=chunk['projection_quality']
                decision=purpose_decision_v2(rights_purposes=perm['purposes'],state=quality['terminal_state'],benchmark=bool(original['metadata'].get('benchmark_group')),
                    risk=int(quality['rule_signals']['high_risk']),split=row['split'],quality_extra=extra)
                assert decision==item['decision']and chunk['quality_decision_ref']==digest([quality,decision,cfg['packing'],VERSION])
                assert chunk['purpose_review_pending']==(not decision['index']['eligible'])
                key=text_hash(' '.join(unicodedata.normalize('NFC',chunk['text']).split()));bit={'train':1,'dev':2,'test':4}[chunk['split']]
                if key not in graph_parent:graph_parent[key]=key;weight[key]=1;bits[key]=bit;canonical[key]=cid
                else:bits[find(key)]|=bit
                for kind,label in [('family',chunk['source_family']),('group',chunk['split_group_id'])]:
                    owner=(kind,label)
                    if owner in owners:join(key,owners[owner])
                    else:owners[owner]=key
                assert cid not in expected_rows
                expected_rows[cid]=chunk;predecisions[cid]=decision;candidate_order.append(cid)
        assert not any(expected_bases.values())and len(candidate_order)==m['projected_graph_rows']and len(graph_parent)==m['projected_unique_texts']
        wanted={cid for key,cid in canonical.items()if bits[find(key)].bit_count()==1};assert len(wanted)==m['projected_graph_selected']
        decisions_path=base/'purpose_decisions.jsonl';bindings[decisions_path]=file_hash(decisions_path)
        selected=set();reasons=Counter();denied=0
        with decisions_path.open()as src:
            for cid,line in zip(candidate_order,src,strict=True):
                actual=json.loads(line);expected=deepcopy(predecisions[cid])
                if cid not in wanted:
                    for purpose in PURPOSES:expected[purpose]['eligible']=False;expected[purpose]['reason_codes']=sorted(set(expected[purpose]['reason_codes']+['not_selected_by_full_frozen_exact_family_group_graph']))
                assert actual==dict(chunk_id=cid,purposes=expected,human_review_performed=False)
                if expected['index']['eligible']:selected.add(cid)
                else:denied+=1;reasons.update(expected['index']['reason_codes'])
        assert denied==m['counts']['denied_projected_packs']and dict(reasons)==m['quarantine_reason_counts']
        ids=set();langs=Counter();indexed_parents=set();lengths={};tokenizer=CjkBigramTokenizer()
        with corpus.open()as src:
            for line in src:
                chunk=json.loads(line);cid=chunk['chunk_id'];assert cid in selected and cid not in ids and chunk==expected_rows[cid]
                assert chunk['projection_quality']['terminal_state']=='content_candidate'and chunk['purpose_review_pending']is False
                assert not re.search(r"(?<![\w'])'",chunk['text'])
                assert not re.search(r'-\{|\}-|\{\{|\}\}|\[\[|\]\]|<\s*/?\s*[A-Za-z][^>]*>',chunk['text'])
                ids.add(cid);langs[chunk['language']]+=1;indexed_parents.add(chunk['record_id']);lengths[cid]=len(tokenizer.tokenize(chunk['text']))
        assert ids==selected and len(ids)==m['index_eligible_chunks']and len(indexed_parents)==m['indexed_parent_records']and dict(langs)==m['by_language']
        index=ShardedBM25Index(base/'index')
        try:
            actual_docs={cid:(doc,split,source,length)for db in index._connections()for cid,doc,split,source,length in db.execute('SELECT chunk_id,doc_id,split,source_id,length FROM docs')}
            assert set(actual_docs)==ids
            for cid in ids:
                row=expected_rows[cid];assert actual_docs[cid]==(row['doc_id'],row['split'],row['source_id'],lengths[cid])
            smoke={query:[hit.chunk_id for hit in index.search(query,top_k=5)]for query in ('wheat irrigation soil','小麦 土壤')}
        finally:index.close()
        assert json.loads((base/'indexed_chunk_ids.json').read_text())==sorted(ids)
        get.cache_clear()
    for path,sha in raws.items():
        assert file_hash(path)==sha;bindings[path]=sha
    for path,sha in bindings.items():assert file_hash(path)==sha
    result=dict(schema_version='wiki-prose-source-index-reference-audit-v1',status='passed',at=now(),run_id=run,
        manifest_sha256=msha,corpus_sha256=m['corpus_sha256'],index_eligible_chunks=len(ids),by_language=dict(langs),
        all_original_parents_and_derived_contracts_checked=observed['parsed_parents_checked'],all_projected_packs_replayed=observed['projected_packs'],
        all_purpose_decisions_and_source_namespace_separation_checked=True,full_exact_family_group_closure_independently_reconstructed=True,
        all_actual_index_ids_fields_lengths_and_parsed_spans_checked=True,actual_index_ids_equal_corpus=True,
        all_accepted_ascii_opening_quotation_signals_absent=True,prior_release_supersession_checked=True,
        all_accepted_residual_wiki_markup_signals_absent=True,
        raw_archive_files_fully_hashed=len(raws),raw_archive_bytes=sum(p.stat().st_size for p in raws),smoke_query_ids=smoke,
        script_sha256=file_hash(Path(__file__).resolve()),formal_R1=0,train=0,
        scope='Every original/derived parent, complete frozen projection protocol, separate text-key graph, purpose decision and accepted field/span/index member checked. Complete referenced compressed source files hashed; individual XML pages were not independently re-extracted from those archives. Scope and quality classifiers replay the same frozen rules, not independent factual/legal calibration or semantic recall; query smoke is not R2. Not globally merged or formal R1.')
    atomic_json(output,result);print(json.dumps(result,ensure_ascii=False,indent=2));return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--config',type=Path,required=True)
    p.add_argument('--run-id',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();audit(a.root,a.config,a.run_id,a.output)
