"""Independently reconstruct a canonical index's selection and frozen closure.

This implementation uses an in-memory union/find graph, independently of the
publisher's SQLite conflict propagation. It grants no source purpose and does
not measure semantic recall, factual accuracy or independent retrieval quality.
"""
from array import array
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from ..acquisition import lease
from ..data_pipeline.contract import digest, file_hash, text_hash
from ..data_pipeline.store import Store
from ..data_pipeline.inventory import atomic_json, now
from .agris_metadata import local
from .index_v2 import ShardedBM25Index

VERSION = 'canonical-consolidation-independent-audit-v4'
ADDED_FIELDS = {'consolidation_source_run', 'consolidation_provenance_restored'}


def canonical_key(text):
    return hashlib.sha256(' '.join(unicodedata.normalize('NFC',text).split()).encode()).hexdigest()


def field_signature(row):
    return digest({key:value for key,value in row.items() if key not in ADDED_FIELDS})


def restore_provenance(row, database, root, raw_hashes):
    """Independently bind the explicit legacy repair to its frozen parent."""
    if row.get('source_hash') and row.get('upstream_locator'):
        return row
    if database is None:
        raise ValueError('missing provenance requires a frozen parent database')
    found=database.execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()
    if found is None:raise ValueError('legacy parent not found')
    parent=Store.unpack(found[0]);start,end=row['char_start'],row['char_end']
    text=parent['content']['text']
    if (not 0<=start<end<=len(text) or text[start:end]!=row['text']
            or row['record_id']!=parent['record_id'] or row['source_family']!=parent['source_family']
            or row['doc_id']!=parent['doc_id'] or row['source_id']!=parent['source_id']):
        raise ValueError('legacy span or parent identity changed')
    inherited=database.execute('SELECT group_id,split FROM split_groups WHERE family=?',
                                (parent['source_family'],)).fetchone()
    if inherited!=(row['split_group_id'],row['split']):
        raise ValueError('legacy frozen parent split changed')
    locator=parent['upstream_locator'];raw=local(root,locator['path'])
    if raw not in raw_hashes:raw_hashes[raw]=file_hash(raw)
    if raw_hashes[raw]!=parent['source_hash']:raise ValueError('legacy original source changed')
    return {**row,'source_hash':parent['source_hash'],'upstream_locator':locator}


class SelectionGraph:
    def __init__(self):
        self.parents=array('I');self.bits=array('B')
        self.families={};self.groups={};self.canonical={};self.key_bits={}
        self.id_texts={}

    def find(self,n):
        while self.parents[n]!=n:
            self.parents[n]=self.parents[self.parents[n]];n=self.parents[n]
        return n

    def join(self,a,b):
        a,b=self.find(a),self.find(b)
        if a!=b:
            low,high=min(a,b),max(a,b);self.parents[high]=low;self.bits[low]|=self.bits[high]

    def add(self,row,cohort):
        n=len(self.parents);bit={'train':1,'dev':2,'test':4}[row['split']]
        self.parents.append(n);self.bits.append(bit);key=canonical_key(row['text'])
        if text_hash(row['text'])!=row['text_sha256']:
            raise ValueError('input text hash mismatch')
        if self.id_texts.setdefault(row['chunk_id'],row['text_sha256'])!=row['text_sha256']:
            raise ValueError('input chunk ID identifies different original text')
        for owner,label in [(self.families,row['source_family']),(self.groups,row['split_group_id'])]:
            if label in owner:self.join(n,owner[label])
            else:owner[label]=n
        if key in self.canonical:self.join(n,self.canonical[key][0])
        else:self.canonical[key]=(n,row['chunk_id'],cohort,field_signature(row))
        self.key_bits[key]=self.key_bits.get(key,0)|bit

    def conflicted(self,n):
        return self.bits[self.find(n)].bit_count()>1

    def expected(self):
        return {key:value for key,value in self.canonical.items() if not self.conflicted(value[0])}


def audit(root,config_path,run_id):
    root=Path(root).resolve()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid audit run ID')
    config_path=Path(config_path).resolve()
    if not config_path.is_relative_to(root):raise ValueError('config outside project')
    cfg=json.loads(config_path.read_text())
    if cfg.get('dedup_text_key')!='nfc-all-whitespace-v2' or cfg.get('conflict_closure')!='whole-frozen-family-v2':
        raise ValueError('audit requires explicit canonical and whole-family modes')
    config_sha=file_hash(config_path);module_sha=file_hash(Path(__file__))
    manifest=root/'data/manifests'/run_id/'consumption.json';manifest_sha=file_hash(manifest)
    m=json.loads(manifest.read_text())
    if (m.get('schema_version')!='consolidated-index-release-v1' or m.get('output_id')!=run_id
            or m.get('indexed_id_coverage')!=1.0 or m.get('config_sha256')!=config_sha
            or m.get('dedup_text_key')!=cfg['dedup_text_key'] or m.get('conflict_closure')!=cfg['conflict_closure']):
        raise ValueError('index/config binding is not a complete canonical release')
    work=root/'data/interim'/(run_id+'-independent-audit')
    with lease(work/'_worker.lock'):
        graph=SelectionGraph();bindings=[];parent_raws={}
        for ref in cfg['inputs']:
            path=local(root,ref['path']);consumption=local(root,ref['consumption_path'])
            if file_hash(path)!=ref['sha256'] or file_hash(consumption)!=ref['consumption_sha256']:
                raise ValueError('frozen input changed before independent audit')
            upstream=json.loads(consumption.read_text())
            if upstream.get('output_id')!=ref['run_id'] or upstream.get('corpus_sha256')!=ref['sha256'] or upstream.get('indexed_id_coverage')!=1.0:
                raise ValueError('input index binding incomplete')
            bindings.extend([(path,ref['sha256']),(consumption,ref['consumption_sha256'])])
            database=None
            try:
                if ref.get('normalized_database'):
                    dbref=ref['normalized_database'];dbpath=local(root,dbref['path'])
                    if file_hash(dbpath)!=dbref['sha256']:raise ValueError('frozen parent database changed')
                    bindings.append((dbpath,dbref['sha256']))
                    database=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)
                    database.execute('PRAGMA query_only=ON')
                with path.open()as reader:
                    for line in reader:
                        row=restore_provenance(json.loads(line),database,root,parent_raws)
                        graph.add(row,ref['run_id'])
            finally:
                if database is not None:database.close()
            atomic_json(work/'_status.json',dict(at=now(),status='reconstructing_selection',
                        run_id=run_id,observed_rows=len(graph.parents),formal_R1=0))
        expected=graph.expected();quarantined=len(graph.canonical)-len(expected)
        initial=sum(bits.bit_count()>1 for bits in graph.key_bits.values())
        family_conflicts=sum(graph.conflicted(n) for n in graph.families.values())
        group_conflicts=sum(graph.conflicted(n) for n in graph.groups.values())
        comparisons={'input_rows':len(graph.parents),'unique_exact_texts_before_conflict_filter':len(graph.canonical),
                     'index_eligible_chunks':len(expected),'index_quarantined_unique_texts':quarantined,
                     'exact_duplicate_rows':len(graph.parents)-len(graph.canonical),
                     'initial_cross_split_text_keys':initial,'source_family_split_conflicts':family_conflicts,
                     'source_group_split_conflicts':group_conflicts}
        if any(m.get(key)!=value for key,value in comparisons.items()):
            raise ValueError('independent selection/closure counts differ from publisher')
        base=root/'data/processed/acquisition-release'/run_id;corpus=base/'knowledge_corpus.jsonl'
        if file_hash(corpus)!=m['corpus_sha256'] or file_hash(base/'lookup.sqlite')!=m['lookup_sha256']:
            raise ValueError('output corpus or lookup changed')
        seen=set();ids=set();counts=Counter();restored=0;raws={}
        with corpus.open()as reader:
            for line in reader:
                row=json.loads(line);key=canonical_key(row['text']);want=expected.get(key)
                if (want is None or key in seen or row['chunk_id']in ids
                        or (row['chunk_id'],row['consolidation_source_run'],field_signature(row))!=want[1:]
                        or text_hash(row['text'])!=row['text_sha256']
                        or len(row['text'])!=row['char_end']-row['char_start']
                        or not row.get('source_hash') or not row.get('upstream_locator')):
                    raise ValueError('output text, identity, provenance, purpose or span changed')
                seen.add(key);ids.add(row['chunk_id']);counts[row['consolidation_source_run']]+=1
                if row.get('consolidation_provenance_restored'):
                    path=local(root,row['upstream_locator']['path'])
                    if path not in raws:raws[path]=file_hash(path)
                    if raws[path]!=row['source_hash']:raise ValueError('restored original changed')
                    restored+=1
        if seen!=set(expected):raise ValueError('output selection coverage incomplete')
        index=ShardedBM25Index(base/'index')
        try:
            if index.manifest['corpus_sha256']!=m['corpus_sha256']:raise ValueError('index corpus binding changed')
            actual={cid for connection in index._connections() for cid, in connection.execute('SELECT chunk_id FROM docs')}
            if actual!=ids:raise ValueError('actual BM25 IDs differ from selected corpus')
        finally:index.close()
        with closing(sqlite3.connect((base/'lookup.sqlite').as_uri()+'?mode=ro',uri=True))as db:
            if {cid for cid, in db.execute('SELECT id FROM chunks')}!=ids:
                raise ValueError('lookup IDs differ from selected corpus')
        for path,sha in bindings+list(parent_raws.items())+[(config_path,config_sha),(manifest,manifest_sha),(Path(__file__),module_sha),
                                  (corpus,m['corpus_sha256']),(base/'lookup.sqlite',m['lookup_sha256'])]:
            if file_hash(path)!=sha:raise ValueError('frozen audit binding changed during verification')
        result=dict(schema_version=VERSION,at=now(),status='passed',run_id=run_id,input_cohorts=len(cfg['inputs']),
                    **comparisons,actual_index_and_lookup_ids_equal_expected=True,
                    all_original_usage_source_and_span_fields_preserved=True,closure_independently_recomputed=True,
                    full_original_row_fields_compared=True,
                    allowed_consolidation_added_fields=sorted(ADDED_FIELDS),
                    retained_by_cohort=dict(counts),provenance_restored_originals_checked=restored,
                    corpus_sha256=m['corpus_sha256'],consumption_sha256=manifest_sha,config_sha256=config_sha,
                    audit_module_sha256=module_sha,formal_R1=0,formal_R3=0,formal_R4=0,
                    scope='Full canonical engineering selection and exact/frozen-family closure audit. '
                          'Per-source reference audits remain separate. No factual/semantic calibration, '
                          'independent relevance result, new source permission or formal R1 acceptance.')
        atomic_json(work/'_status.json',dict(at=now(),status='completed',run_id=run_id,
                    selected_records=len(ids),formal_R1=0))
        return result
