"""Frozen, posting-gated union over already materialized local BM25 indices.

The membership database is the serving index view: excluded IDs never enter
document frequencies, average length, scoring, pagination or parent contexts.
No source text, posting or historical split is rewritten. This remains an
engineering corpus; lexical relations do not certify factual equivalence.
"""
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import zlib

from .acquisition import lease
from .auto_release.agris_metadata import local
from .auto_release.canonical_audit import SelectionGraph, field_signature, restore_provenance
from .auto_release.corpus_context import key as context_key, merge
from .auto_release.index_v2 import ShardedBM25Index
from .data_pipeline.contract import digest, file_hash, text_hash
from .data_pipeline.inventory import atomic_json, now
from .data_pipeline.store import Store
from .text import CjkBigramTokenizer

VERSION='frozen-selection-index-view-v1'
AUDIT_VERSION='frozen-selection-index-independent-audit-v1'
CONTEXT_FIELDS=('language','crop','region','growth_stage','validity','applicable_conditions')


def json_rows(path):
    with Path(path).open(encoding='utf-8')as source:
        for line in source:yield json.loads(line)


def input_rows(root,reference,bindings=None):
    """Repeat the already frozen legacy provenance repair, never infer a grant."""
    database=None;raw_hashes={}
    try:
        for row in json_rows(root/reference['path']):
            if not row.get('source_hash')or not row.get('upstream_locator'):
                if database is None:
                    pref=reference.get('normalized_database')
                    if pref is None:raise ValueError('missing source provenance requires an explicit frozen parent')
                    path=verify(root,pref);database=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                    if bindings is not None:bindings.append(pref)
                row=restore_provenance(row,database,root,raw_hashes);row['consolidation_provenance_restored']=True
            yield row
    finally:
        if database is not None:database.close()
        if bindings is not None:
            bindings.extend(dict(path=str(path.relative_to(root)),sha256=sha)for path,sha in raw_hashes.items())


def unpack(blob):
    inflater=zlib.decompressobj();raw=inflater.decompress(blob,64*1024**2+1)
    if len(raw)>64*1024**2 or not inflater.eof:raise ValueError('oversized source record')
    return json.loads(raw)


@lru_cache(maxsize=512)
def _verified(path,size,mtime,sha):
    if file_hash(Path(path))!=sha:raise ValueError('frozen view dependency changed')
    return True


def verify(root,ref):
    path=local(root,ref['path']);st=path.stat()
    if path.is_symlink():raise ValueError('view dependency is a symlink')
    _verified(str(path),st.st_size,st.st_mtime_ns,ref['sha256']);return path


def parent_reference(root,cohort):
    for _ in range(6):
        path=verify(root,dict(path=cohort['consumption_path'],sha256=cohort['consumption_sha256']))
        m=json.loads(path.read_text())
        if m.get('source_parent_database'):return m['source_parent_database']
        if m.get('input_database_sha256') and re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',m.get('base_run','')):
            return dict(path=f"data/quarantine/full-unification/{m['base_run']}/state.sqlite",sha256=m['input_database_sha256'])
        if cohort.get('normalized_database'):return cohort['normalized_database']
        if not isinstance(m.get('input'),dict):break
        cohort=m['input']
    raise ValueError('no frozen parent database for '+cohort['run_id'])


def parent_fields(parent,chunk,reference):
    text=parent['content']['text'];a,b=chunk['char_start'],chunk['char_end']
    if (parent['record_id']!=chunk['record_id'] or parent['doc_id']!=chunk['doc_id']
            or parent['source_hash']!=chunk['source_hash'] or text_hash(text)!=chunk['doc_version']
            or not 0<=a<b<=len(text) or text[a:b]!=chunk['text']):
        raise ValueError('parent/source/version/span mismatch during metadata inheritance')
    md=parent['metadata'];fields={};states={}
    for name in CONTEXT_FIELDS:
        value=md.get(name)
        if value in (None,'',[],{}):value=None
        if name in chunk and chunk[name]!=value:raise ValueError('existing contextual field would be overwritten')
        fields[name]=value;states[name]='parent_metadata_inherited_unvalidated' if value is not None else 'not_recorded_in_frozen_parent_metadata'
    return dict(fields=fields,parent_chars=len(text),parent_reference=reference,parent_record_id=parent['record_id'],
        parent_payload_sha256=digest(parent),field_states=states,
        scope='Exact frozen parent metadata inheritance, including any upstream automatic labels. No new extraction, agronomic applicability, validity or factual calibration inferred; null retains an explicit missing reason.')


def enrich(row,cohort,metadata):
    result=dict(row);result['consolidation_source_run']=cohort
    result.update(metadata['fields']);result['context_metadata_provenance']={k:v for k,v in metadata.items()if k not in ('fields','parent_chars')}
    return result


def source_spec(root,run_id):
    base=root/'data/processed/acquisition-release'/run_id;mp=root/'data/manifests'/run_id/'consumption.json'
    m=json.loads(mp.read_text())
    if m.get('indexed_id_coverage')!=1.0 or m.get('output_id')!=run_id:raise ValueError('incomplete physical index source')
    index=ShardedBM25Index(base/'index')
    try:
        if index.manifest['corpus_sha256']!=m['corpus_sha256']:raise ValueError('physical index corpus mismatch')
        refs=[mp,base/'consumption.json',base/'knowledge_corpus.jsonl',base/'index/manifest.json']+index.shard_paths
        if file_hash(refs[1])!=file_hash(mp) or file_hash(refs[2])!=m['corpus_sha256']:raise ValueError('physical source binding changed')
        return dict(run_id=run_id,base=str(base.relative_to(root)),corpus_path=str((base/'knowledge_corpus.jsonl').relative_to(root)),dependencies=[dict(path=str(p.relative_to(root)),sha256=file_hash(p))for p in refs],index_manifest=index.manifest)
    finally:index.close()


def lexical_source_bindings(root,a,inputs,physical_runs):
    """Require the audited view's complete frozen leaf set to remain present."""
    if a.get('source_kind','jsonl')=='jsonl':
        ref=dict(path=a['corpus_path'],sha256=a['corpus_sha256']);verify(root,ref)
        if not any(json.loads((root/'data/manifests'/name/'consumption.json').read_text()).get('corpus_sha256')==a['corpus_sha256']for name in physical_runs):
            raise ValueError('lexical audit is not bound to a physical source corpus')
        return [ref]
    if a.get('source_kind')!='selected_view':raise ValueError('unknown lexical audit source')
    ref=a['source_view'];mp=verify(root,ref);source=json.loads(mp.read_text())
    name=source.get('output_id','')
    if (source.get('schema_version')!=VERSION or source.get('status')!='ready' or source.get('indexed_id_coverage')!=1.0
            or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',name)or source.get('corpus_sha256')!=a['corpus_sha256']
            or a.get('consumption_sha256')!=ref['sha256'] or a.get('metrics',{}).get('observed_records')!=source['index_eligible_chunks']):
        raise ValueError('lexical audit selected source binding mismatch')
    by_name={i['run_id']:i for i in inputs}
    if not source.get('inputs')or any(by_name.get(i['run_id'])!=i for i in source['inputs']):
        raise ValueError('audited view leaves are not an identical frozen subset of the new union')
    selection=dict(path=f'data/processed/acquisition-release/{name}/selection.sqlite',sha256=source['selection_sha256'])
    refs=[ref,selection,dict(path=f'data/processed/acquisition-release/{name}/consumption.json',sha256=ref['sha256'])]
    dependencies=a.get('dependencies',[])
    if selection not in dependencies:raise ValueError('lexical audit lacks frozen selected membership dependency')
    refs.extend(dependencies)
    for item in refs:verify(root,item)
    return refs


def structural_scope_exclusions(root,reference,inputs,lexical_audits,wanted):
    """Only subtract audited IDs from an identical, frozen pre-filter set."""
    report=json.loads(verify(root,reference).read_text())
    if (report.get('schema_version')!='jats-nested-media-scope-v1'or report.get('status')!='complete'
            or report.get('all_selected_parents_evaluated')is not True
            or report.get('all_jats_position_nodes_and_original_hashes_verified')is not True):raise ValueError('complete structural scope audit required')
    source_ref=report['source_view'];source=json.loads(verify(root,source_ref).read_text())
    if (source.get('schema_version')!=VERSION or source.get('status')!='ready'
            or source['inputs']!=inputs or source['lexical_audits']!=lexical_audits
            or source['selection_sha256']!=report['source_selection_sha256']
            or source['corpus_sha256']!=report['source_corpus_sha256']):raise ValueError('structural source is not the identical frozen union')
    source_name=source['output_id']
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',source_name):raise ValueError('invalid structural source ID')
    selection=dict(path=f'data/processed/acquisition-release/{source_name}/selection.sqlite',sha256=source['selection_sha256'])
    path=verify(root,selection)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True))as db:
        if {cid for cid, in db.execute('SELECT cid FROM selected')}!=set(wanted):raise ValueError('structural source membership differs from complete graph selection')
    refs=[reference,source_ref,selection,report['exclusions'],report['raw_bindings']]+report['dependencies']
    for ref in refs:verify(root,ref)
    blocked=set()
    for item in json_rows(local(root,report['exclusions']['path'])):
        cid=item['chunk_id']
        if cid not in wanted or cid in blocked or item.get('reason')!='flattened_block_contains_excluded_media':raise ValueError('invalid structural exclusion member')
        blocked.add(cid)
    if len(blocked)!=report['counts']['excluded_selected_chunks']:raise ValueError('structural exclusion count differs')
    raw=json.loads(local(root,report['raw_bindings']['path']).read_text())
    for ref in raw:verify(root,ref)
    return blocked,refs,raw


def wiki_scope_exclusions(root,reference,inputs,lexical_audits,structural_audit,wanted):
    """Subtract source-node-verified nonprose from the identical prior selection."""
    report=json.loads(verify(root,reference).read_text())
    if (report.get('schema_version')!='selected-wiki-nonprose-audit-v1' or report.get('status')!='complete'
            or report.get('all_selected_wiki_cohorts_evaluated')is not True
            or report.get('all_archived_heading_node_chains_verified')is not True):raise ValueError('complete Wiki section audit required')
    source_ref=report['source_view'];source=json.loads(verify(root,source_ref).read_text())
    if (source.get('schema_version')!=VERSION or source.get('status')!='ready' or source['inputs']!=inputs
            or source['lexical_audits']!=lexical_audits or source.get('structural_audit')!=structural_audit
            or source.get('wiki_section_audit') or source['selection_sha256']!=report['source_selection_sha256']
            or source['corpus_sha256']!=report['source_corpus_sha256']):raise ValueError('Wiki section source differs from exact prior selection')
    selection=dict(path=f"data/processed/acquisition-release/{source['output_id']}/selection.sqlite",sha256=source['selection_sha256'])
    with closing(sqlite3.connect(verify(root,selection).as_uri()+'?mode=ro',uri=True))as db:
        if {cid for cid, in db.execute('SELECT cid FROM selected')}!=set(wanted):raise ValueError('Wiki section source selected ID set differs')
    refs=[reference,source_ref,selection,report['exclusions'],report['checked']]+report['dependencies']
    for ref in refs:verify(root,ref)
    blocked=set()
    for item in json_rows(local(root,report['exclusions']['path'])):
        cid=item['chunk_id']
        if cid not in wanted or cid in blocked or item.get('reason')!='non_prose_section' or not item.get('non_prose_overlaps'):raise ValueError('invalid Wiki exclusion member')
        blocked.add(cid)
    if len(blocked)!=report['counts']['excluded_selected_chunks']:raise ValueError('Wiki exclusion count differs')
    return blocked,refs


class View:
    def __init__(self,root,manifest,base):
        self.root=Path(root).resolve();self.m=manifest;self.base=Path(base).resolve();self.indexes={};self.corpora={};self.allowed={}
        self.db=None
        if manifest.get('schema_version')!=VERSION or manifest.get('status')!='ready':raise ValueError('not a complete selected index view')
        try:
            path=verify(self.root,dict(path=str((self.base/'selection.sqlite').relative_to(self.root)),sha256=manifest['selection_sha256']))
            self.db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);self.db.execute('PRAGMA query_only=ON')
            for n,ref in enumerate(manifest['index_sources']):
                for dependency in ref['dependencies']:verify(self.root,dependency)
                base=local(self.root,ref['base']);self.indexes[n]=ShardedBM25Index(base/'index')
                if self.indexes[n].manifest!=ref['index_manifest']:raise ValueError('physical index manifest changed')
                self.corpora[n]=local(self.root,ref['corpus_path']).open('rb')
            self.n=manifest['index_eligible_chunks'];self.total_length=manifest['total_selected_token_length']
        except BaseException:self.close();raise

    def close(self):
        for index in self.indexes.values():index.close()
        for handle in self.corpora.values():handle.close()
        if self.db is not None:self.db.close()

    def get(self,cid):
        selected=self.db.execute('SELECT origin,cohort,pkey,row_sha,byte_offset,byte_length FROM selected WHERE cid=?',(cid,)).fetchone()
        if selected is None:raise ValueError('chunk is outside selected serving view')
        origin,cohort,pkey,sha,offset,size=selected
        if not 0<size<=64*1024**2:raise ValueError('selected source row exceeds size boundary')
        handle=self.corpora[origin];handle.seek(offset);row=json.loads(handle.read(size))
        if row['chunk_id']!=cid or field_signature(row)!=sha:raise ValueError('selected original row changed')
        metadata=unpack(self.db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()[0])
        return enrich(row,cohort,metadata)

    def page(self,after,limit):
        if type(after)is not int or not 0<=after<2**63 or type(limit)is not int or not 1<=limit<=20:raise ValueError('invalid selected view page')
        rows=self.db.execute('SELECT ordinal,cid FROM selected WHERE ordinal>? ORDER BY ordinal LIMIT ?',(after,limit+1)).fetchall()
        items=[dict(ordinal=n,chunk_id=cid,record=self.get(cid))for n,cid in rows[:limit]]
        return items,items[-1]['ordinal']if len(rows)>limit else None

    def search(self,query,top_k=5):
        if type(top_k)is not int or not 1<=top_k<=64:raise ValueError('view supports top-k 1..64')
        first=self.indexes[0];terms=Counter(CjkBigramTokenizer(include_unigrams=first.manifest['include_unigrams']).tokenize(query))
        if not terms:return []
        if not self.allowed:
            for origin,cid in self.db.execute('SELECT origin,cid FROM selected'):self.allowed.setdefault(origin,set()).add(cid)
        postings={};df=Counter()
        for origin,index in self.indexes.items():
            allowed=self.allowed.get(origin,set())
            for shard,db in enumerate(index._connections()):
                for term in terms:
                    values=[row for row in db.execute('SELECT chunk_id,tf,length FROM postings WHERE term=?',(term,))if row[0]in allowed]
                    if values:postings[(origin,shard,term)]=values;df[term]+=len(values)
        avg=self.total_length/self.n;scores=defaultdict(float)
        for (_,_,term),values in postings.items():
            idf=math.log(1+(self.n-df[term]+.5)/(df[term]+.5))
            for cid,tf,length in values:
                scores[cid]+=idf*tf*(first.k1+1)/(tf+first.k1*(1-first.b+first.b*length/avg))
        return [dict(chunk_id=cid,score=score,record=self.get(cid))for cid,score in sorted(scores.items(),key=lambda x:(-x[1],x[0]))[:top_k]]

    def context(self,cid):
        selected=self.db.execute('SELECT pkey FROM selected WHERE cid=?',(cid,)).fetchone()
        if selected is None:raise ValueError('context chunk is outside selected serving view')
        pkey=selected[0];rows=[self.get(cid)for cid, in self.db.execute('SELECT cid FROM selected WHERE pkey=? ORDER BY ordinal',(pkey,))]
        segments,ids=merge(rows);first=rows[0];md=unpack(self.db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()[0])
        result={k:first.get(k)for k in ('record_id','doc_id','doc_version','source_id','source_hash','rights_decision_ref','source_attribution','license','license_scope','evidence_level','split')}
        result.update(schema_version='indexed-parent-context-v1',source_complete=len(segments)==1 and segments[0]['start']==0 and text_hash(segments[0]['text'])==first['doc_version'],
            parent_chars=md['parent_chars'],segments=segments,chunk_ids=ids,covered_chars=sum(s['end']-s['start']for s in segments),
            scope='Only selected, actually indexed source spans. Excluded and missing intervals remain gaps; no new permission or knowledge count.')
        return result


def build(root,config_path,run_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve();cfg=json.loads(config_path.read_text());cfgsha=file_hash(config_path);module_sha=file_hash(Path(__file__))
    if cfg['schema_version']!=VERSION or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid selection view config/run')
    dest=root/'data/processed/acquisition-release'/run_id;mp=root/'data/manifests'/run_id/'consumption.json';work=root/'data/interim'/run_id
    bindings=[dict(path=str(config_path.relative_to(root)),sha256=cfgsha)]
    def space():
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:raise OSError('selection view disk reserve')
    with lease(work/'_worker.lock'):
        if dest.exists()or mp.exists():raise FileExistsError('immutable selection view exists')
        for reference in cfg.get('reference_audits',[]):verify(root,reference);bindings.append(reference)
        space();graph=SelectionGraph();id_node={};inputs=cfg['inputs'];seen_names=set()
        all_names={ref['run_id']for ref in inputs}
        for ref in inputs:
            if ref['run_id']in seen_names:raise ValueError('duplicate input cohort')
            seen_names.add(ref['run_id']);path=verify(root,dict(path=ref['path'],sha256=ref['sha256']))
            manifest=verify(root,dict(path=ref['consumption_path'],sha256=ref['consumption_sha256']));m=json.loads(manifest.read_text())
            if (m.get('schema_version')not in ('acquisition-index-release-v1','acquisition-index-release-v2','agris-metadata-index-release-v1')
                    or m.get('indexed_id_coverage')!=1.0 or m.get('output_id')!=ref['run_id']or m.get('corpus_sha256')!=ref['sha256']
                    or all_names.intersection(m.get('supersedes',[]))):raise ValueError('unverified/superseded source')
            bindings.extend([dict(path=ref['path'],sha256=ref['sha256']),dict(path=ref['consumption_path'],sha256=ref['consumption_sha256'])])
            for row in input_rows(root,ref,bindings):
                id_node.setdefault(row['chunk_id'],len(graph.parents));graph.add(row,ref['run_id'])
            print('selection input',ref['run_id'],len(graph.parents),flush=True);space()
        exact_expected=graph.expected();lexical_edges=0
        for ref in cfg['lexical_audits']:
            ap=verify(root,ref);a=json.loads(ap.read_text());bindings.append(ref)
            if a.get('schema_version')!='global-lexical-near-audit-v1'or a.get('status')!='lexical_audit_complete':raise ValueError('incomplete lexical evidence')
            bindings.extend(lexical_source_bindings(root,a,inputs,cfg['index_source_runs']))
            for artifact in a['artifacts']:
                path=verify(root,artifact);bindings.append(artifact)
                if path.name!='relations.jsonl':continue
                for edge in json_rows(path):
                    x,y=edge['left_chunk_id'],edge['right_chunk_id']
                    if x not in id_node or y not in id_node:raise ValueError('lexical endpoint outside frozen leaf union')
                    graph.join(id_node[x],id_node[y]);lexical_edges+=1
        expected=graph.expected();wanted={value[1]:(key,value)for key,value in expected.items()}
        structural_blocked=set();structural_raw=[]
        if cfg.get('structural_audit'):
            structural_blocked,structural_refs,structural_raw=structural_scope_exclusions(root,cfg['structural_audit'],inputs,cfg['lexical_audits'],wanted)
            bindings.extend(structural_refs)
            wanted={cid:value for cid,value in wanted.items()if cid not in structural_blocked}
        wiki_blocked=set()
        if cfg.get('wiki_section_audit'):
            wiki_blocked,wiki_refs=wiki_scope_exclusions(root,cfg['wiki_section_audit'],inputs,cfg['lexical_audits'],cfg.get('structural_audit'),wanted)
            bindings.extend(wiki_refs)
            wanted={cid:value for cid,value in wanted.items()if cid not in wiki_blocked}
        if not wanted:raise ValueError('empty view')
        specs=[source_spec(root,name)for name in cfg['index_source_runs']]
        for spec in specs:bindings.extend(spec['dependencies'])
        models=[spec['index_manifest']for spec in specs]
        if any(any(m.get(k)!=models[0].get(k)for k in ('tokenizer_id','include_unigrams','k1','b'))for m in models):raise ValueError('incompatible physical tokenization/BM25 parameters')
        staging=work/'_release';staging.mkdir();db=sqlite3.connect(staging/'selection.sqlite');db.execute('PRAGMA journal_mode=OFF')
        db.executescript('CREATE TABLE selected(ordinal INTEGER PRIMARY KEY,cid TEXT UNIQUE,origin INTEGER,cohort TEXT,pkey TEXT,row_sha TEXT,length INTEGER,byte_offset INTEGER,byte_length INTEGER);CREATE TABLE metadata(pkey TEXT PRIMARY KEY,payload BLOB);CREATE INDEX selected_parent ON selected(pkey);')
        # Physical sources are ordered: a selected ID is served from exactly one.
        owners={}
        for origin,spec in enumerate(specs):
            index=ShardedBM25Index(local(root,spec['base'])/'index')
            try:
                for connection in index._connections():
                    for cid,doc,split,source,length in connection.execute('SELECT chunk_id,doc_id,split,source_id,length FROM docs'):
                        if cid in wanted and cid not in owners:owners[cid]=(origin,doc,split,source,length)
            finally:index.close()
        if set(owners)!=set(wanted):raise ValueError('selected IDs not completely backed by physical BM25 docs')
        pointers={}
        for origin,spec in enumerate(specs):
            with local(root,spec['corpus_path']).open('rb')as source:
                while True:
                    offset=source.tell();line=source.readline()
                    if not line:break
                    row=json.loads(line);cid=row['chunk_id']
                    if cid in owners and owners[cid][0]==origin:
                        if cid in pointers:raise ValueError('duplicate physical corpus ID')
                        pointers[cid]=(offset,len(line),field_signature(row))
        if set(pointers)!=set(wanted):raise ValueError('physical source corpus pointer coverage incomplete')
        parent_dbs={};parent_refs={};counts=Counter();metadata_counts=Counter();total_length=0;n=0;logical=hashlib.sha256()
        @lru_cache(maxsize=256)
        def load_parent(path,rid):
            found=parent_dbs[path].execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()
            if found is None:raise ValueError('frozen normalized parent missing')
            return unpack(found[0])
        try:
            for ref in inputs:
                pref=parent_reference(root,ref);parent_refs[ref['run_id']]=pref;path=verify(root,pref);bindings.append(pref)
                if not path.is_relative_to(root/'data/quarantine/full-unification'):raise ValueError('parent database outside frozen normalization')
                if str(path)not in parent_dbs:parent_dbs[str(path)]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                parent_db=parent_dbs[str(path)]
                for row in input_rows(root,ref,bindings):
                    cid=row['chunk_id'];expected_entry=wanted.get(cid)
                    if expected_entry is None or expected_entry[1][2]!=ref['run_id']:continue
                    origin,doc,split,source,length=owners[cid]
                    if (doc,split,source)!=(row['doc_id'],row['split'],row['source_id']):raise ValueError('physical BM25 document identity differs')
                    offset,size,physical_sha=pointers[cid]
                    if physical_sha!=field_signature(row):raise ValueError('physical source corpus does not preserve every original field')
                    row['consolidation_source_run']=ref['run_id'];pkey=context_key(row)
                    parent=load_parent(str(path),row['record_id']);text=parent['content']['text']
                    if (parent['record_id']!=row['record_id']or parent['doc_id']!=row['doc_id']or parent['source_hash']!=row['source_hash']
                            or not 0<=row['char_start']<row['char_end']<=len(text)or text[row['char_start']:row['char_end']]!=row['text']):raise ValueError('selected child differs from archived parent')
                    found=db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()
                    if found:md=unpack(found[0])
                    else:
                        md=parent_fields(parent,row,pref);db.execute('INSERT INTO metadata VALUES(?,?)',(pkey,Store.pack(md)))
                    # Every child must still match its parent, including non-contiguous source order.
                    if md['parent_record_id']!=row['record_id']:raise ValueError('context group identity mismatch')
                    n+=1;db.execute('INSERT INTO selected VALUES(?,?,?,?,?,?,?,?,?)',(n,cid,origin,ref['run_id'],pkey,field_signature(row),length,offset,size));counts[ref['run_id']]+=1;total_length+=length
                    for name,value in md['fields'].items():metadata_counts[name+'_known' if value is not None else name+'_null']+=1
                    logical.update((json.dumps(enrich(row,ref['run_id'],md),ensure_ascii=False,sort_keys=True)+'\n').encode())
                    if n%10000==0:db.commit();space()
                print('selected physical rows',ref['run_id'],n,flush=True)
        finally:
            load_parent.cache_clear()
            for connection in parent_dbs.values():connection.close()
        if n!=len(wanted):raise ValueError('selected row coverage mismatch')
        db.commit();parent_count=db.execute('SELECT count(*)FROM metadata').fetchone()[0];db.close()
        # Check input membership, corpus, code, shard and parent bindings again.
        unique={ref['path']:ref for ref in bindings}
        for ref in unique.values():
            if file_hash(local(root,ref['path']))!=ref['sha256']:raise ValueError('dependency changed during view construction')
        for ref in structural_raw:
            if file_hash(local(root,ref['path']))!=ref['sha256']:raise ValueError('structural source changed during view construction')
        if file_hash(Path(__file__))!=module_sha:raise ValueError('view implementation changed during construction')
        result=dict(schema_version=VERSION,status='ready',at=now(),output_id=run_id,index_role='consolidated_view',
            inputs=inputs,input_cohorts=[r['run_id']for r in inputs],cohort_count=len(inputs),retained_by_cohort=dict(counts),
            index_eligible_chunks=n,indexed_id_coverage=1.0,total_selected_token_length=total_length,parent_contexts=parent_count,
            metadata_counts=dict(metadata_counts),parent_references=parent_refs,index_sources=specs,
            selection_sha256=file_hash(staging/'selection.sqlite'),corpus_sha256=logical.hexdigest(),
            corpus_storage='logical_selected_jsonl_stream_not_materialized',config_sha256=cfgsha,module_sha256=module_sha,
            input_rows=len(graph.parents),exact_unique_before_closure=len(graph.canonical),exact_only_selected=len(exact_expected),
            additional_quarantine_from_lexical_closure=len(exact_expected)-len(expected),lexical_relation_edges_consumed=lexical_edges,
            structural_audit=cfg.get('structural_audit'),additional_quarantine_from_structural_scope=len(structural_blocked),
            wiki_section_audit=cfg.get('wiki_section_audit'),additional_quarantine_from_wiki_sections=len(wiki_blocked),
            lexical_audits=cfg['lexical_audits'],reference_audits=cfg.get('reference_audits',[]),dependencies=list(unique.values()),formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,
            semantic_duplicate_recall='not_measured',expert_calibration='not_measured',
            scope='Frozen membership-gated union of existing physical lexical indices. All selected IDs and original fields backed by real BM25 documents and byte-addressed frozen corpus rows; global statistics use only selected IDs. Exact/family and observed lexical cross-split closures quarantined. New leaves have not received a new full semantic/lexical recall audit. Not independent factual, relevance or formal R1 acceptance.')
        atomic_json(staging/'consumption.json',result);dest.parent.mkdir(parents=True,exist_ok=True);staging.rename(dest);atomic_json(mp,result);return result


def activate(root,run_id,audit_path,expected_active_run):
    root=Path(root).resolve();ap=Path(audit_path).resolve()
    if not ap.is_relative_to(root/'docs/research'):raise ValueError('view audit must be in research reports')
    report=json.loads(ap.read_text());asha=file_hash(ap);mp=root/'data/manifests'/run_id/'consumption.json';msha=file_hash(mp);m=json.loads(mp.read_text())
    flags=('complete_selection_independently_reconstructed','all_original_fields_preserved','all_actual_index_members_verified',
           'all_parent_metadata_and_child_spans_verified','logical_corpus_hash_verified','selected_context_membership_verified')
    if (report.get('schema_version')!=AUDIT_VERSION or report.get('status')!='passed'or report.get('run_id')!=run_id
            or report.get('consumption_sha256')!=msha or any(report.get(k)is not True for k in flags)
            or report.get('index_eligible_chunks')!=m['index_eligible_chunks']or report.get('corpus_sha256')!=m['corpus_sha256']):raise ValueError('complete independent selection audit required')
    structural=report.get('structural_scope_reference_verification')or {}
    if (not m.get('structural_audit')or structural.get('status')!='passed'
            or structural.get('all_source_parents_independently_evaluated')is not True
            or structural.get('exact_exclusion_ids_fields_blocks_and_counts_equal')is not True):raise ValueError('independent complete nested JATS scope verification required before activation')
    wiki=report.get('wiki_section_reference_verification')or {}
    if m.get('wiki_section_audit') and (wiki.get('status')!='passed' or wiki.get('all_selected_wiki_independently_evaluated')is not True
            or wiki.get('exact_exclusion_ids_spans_and_paths_equal')is not True):raise ValueError('independent complete Wiki section verification required before activation')
    base=root/'data/processed/acquisition-release'/run_id
    if m.get('schema_version')!=VERSION or file_hash(base/'consumption.json')!=msha:raise ValueError('view manifest changed')
    view=View(root,m,base);view.close()
    if file_hash(ap)!=asha:raise ValueError('view audit changed')
    with lease(root/'data/interim/consolidated-index-activation/_worker.lock'):
        p=root/'data/manifests/active-consolidated-index.json';old=json.loads(p.read_text())
        if old.get('run_id')!=expected_active_run or file_hash(local(root,old['consumption_path']))!=old['consumption_sha256']:raise ValueError('active index advanced or changed')
        atomic_json(p,dict(schema_version='active-consolidated-index-v1',run_id=run_id,consumption_path=str(mp.relative_to(root)),consumption_sha256=msha,audit_path=str(ap.relative_to(root)),audit_sha256=asha))
    return m
