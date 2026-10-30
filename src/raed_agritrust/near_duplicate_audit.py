"""Global lexical near-duplicate audit over a frozen engineering corpus.

Four 16-bit partitions enumerate every SimHash pair at Hamming distance <=3,
without a recent-row window or candidate cap. Exact token-shingle Jaccard then
checks candidates. The signature criterion is not a semantic recall guarantee.
Relations propose leakage groups, not factual equivalence or content deletion.
"""
from array import array
from collections import Counter
from functools import lru_cache
from hashlib import blake2b, sha256
from itertools import groupby
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import time
import unicodedata
import zlib

from .acquisition import lease
from .data_pipeline.contract import digest, file_hash
from .data_pipeline.inventory import atomic_json, now

VERSION = 'global-lexical-near-audit-v1'
MASK = (1 << 64) - 1
TOKENS = re.compile(r'[\u3400-\u9fff]|[^\W_]+', re.UNICODE)


def tokens(text):
    return TOKENS.findall(unicodedata.normalize('NFC', text).casefold())


def shingles(values, width):
    return {tuple(values[i:i+width]) for i in range(len(values)-width+1)}


def signature(features):
    """Unit-weight 64-bit SimHash using bit-sliced integer counters."""
    if not features:
        return None
    planes = []
    for feature in features:
        carry = int.from_bytes(blake2b(json.dumps(feature, ensure_ascii=False, separators=(',', ':')).encode(),
                                      digest_size=8, person=b'raed-near-v1').digest(), 'big')
        level = 0
        while carry:
            if level == len(planes):
                planes.append(carry)
                break
            carry, planes[level] = planes[level] & carry, planes[level] ^ carry
            level += 1
    # A bit is positive only for a strict majority. Ties consistently become 0.
    threshold = len(features)//2 + 1
    greater, equal = 0, MASK
    for level in range(max(len(planes), threshold.bit_length())-1, -1, -1):
        value = planes[level] if level < len(planes) else 0
        if threshold & (1 << level):
            equal &= value
        else:
            greater |= equal & value
            equal &= ~value & MASK
    return (greater | equal) & MASK


def band_value(value, band):
    return (value >> (16*band)) & 65535


def band_pairs(rows, band):
    """One bucket; output a radius-3 pair once, in its first matching band."""
    for i, (left, a) in enumerate(rows):
        for j in range(i+1, len(rows)):
            right, b = rows[j]
            if any(band_value(a, prior) == band_value(b, prior) for prior in range(band)):
                continue
            distance = (a ^ b).bit_count()
            if distance <= 3:
                yield left, right, distance


class Groups:
    def __init__(self, size):
        self.parent = array('I', range(size))

    def find(self, value):
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, left, right):
        a, b = self.find(left), self.find(right)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def protected_profile(text):
    return (tuple(re.findall(r'[-+]?\d+(?:[.,]\d+)*\s*(?:%|[a-zA-Z²³/]+)?', text)),
            tuple(re.findall(r'不得|不能|禁止|不应|禁用|\b(?:not|never|without|must|only)\b', text, re.I)))


class FrozenSource:
    """Read physical JSONL or every selected ID without a second corpus copy."""
    def __init__(self, root, cfg, frozen):
        self.root=root;self.cfg=cfg;self.frozen=frozen
        self.kind=cfg.get('source_kind','jsonl')
        self.bindings=[];self.code_bindings=[];self.description={'source_kind':self.kind}
        if self.kind=='jsonl':
            path=(root/cfg['corpus_path']).resolve()
            if not path.is_relative_to(root)or file_hash(path)!=cfg['corpus_sha256']:
                raise ValueError('frozen input changed')
            self.path=path;self.bindings.append(dict(path=str(path.relative_to(root)),sha256=cfg['corpus_sha256']))
            self.description['corpus_path']=str(path.relative_to(root))
        elif self.kind=='selected_view':
            from . import selection_view
            name=frozen.get('output_id','')
            if (frozen.get('schema_version')!=selection_view.VERSION or frozen.get('status')!='ready'
                    or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',name)
                    or frozen.get('corpus_storage')!='logical_selected_jsonl_stream_not_materialized'):
                raise ValueError('not a complete frozen selected view')
            self.base=root/'data/processed/acquisition-release'/name
            self.bindings=[dict(path=str((self.base/'consumption.json').relative_to(root)),sha256=cfg['consumption_sha256']),
                dict(path=str((self.base/'selection.sqlite').relative_to(root)),sha256=frozen['selection_sha256'])]
            self.code_bindings=[(Path(selection_view.__file__),file_hash(Path(selection_view.__file__)))]
            self.bindings.extend(frozen.get('dependencies',[]))
            for source in frozen['index_sources']:self.bindings.extend(source['dependencies'])
            if file_hash(self.base/'consumption.json')!=cfg['consumption_sha256']:raise ValueError('selected manifest copy changed')
            self.description['source_view']=dict(path=cfg['consumption_path'],sha256=cfg['consumption_sha256'])
            self.description['source_reader_module_sha256']=self.code_bindings[0][1]
            self.description['logical_corpus_verification']='all selected rows reserialized in frozen ordinal order and SHA-256 matched'
        else:raise ValueError('unsupported audit source kind')

    def rows(self):
        if self.kind=='jsonl':
            with self.path.open(encoding='utf-8')as source:
                for line in source:yield json.loads(line)
        else:
            from .selection_view import View
            view=View(self.root,self.frozen,self.base);logical=sha256()
            try:
                for cid, in view.db.execute('SELECT cid FROM selected ORDER BY ordinal'):
                    row=view.get(cid)
                    logical.update((json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n').encode())
                    yield row
                if logical.hexdigest()!=self.cfg['corpus_sha256']:raise ValueError('selected logical corpus hash mismatch')
            finally:view.close()


def run(root, config_path, run_id, max_hours=24):
    root = Path(root).resolve()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,90}', run_id) or not 0 < max_hours <= 24:
        raise ValueError('invalid run ID/time boundary')
    config_path = Path(config_path).resolve()
    cfg = json.loads(config_path.read_text())
    if cfg['schema_version'] != VERSION or cfg['hamming_radius'] != 3 or cfg['shingle_width'] != 3:
        raise ValueError('unsupported audit configuration')
    threshold = cfg['jaccard_min_percent']
    if not 80 <= threshold <= 100 or not 5 <= cfg['min_features'] <= 100:
        raise ValueError('invalid lexical threshold')
    manifest = root/cfg['consumption_path']
    if not config_path.is_relative_to(root) or not manifest.resolve().is_relative_to(root):
        raise ValueError('input outside project')
    if file_hash(manifest) != cfg['consumption_sha256']:
        raise ValueError('frozen input changed')
    frozen = json.loads(manifest.read_text())
    if frozen.get('indexed_id_coverage') != 1.0 or frozen['corpus_sha256'] != cfg['corpus_sha256']:
        raise ValueError('input was not fully indexed')
    source_spec=FrozenSource(root,cfg,frozen)
    config_sha = file_hash(config_path); module_sha = file_hash(Path(__file__))
    work = root/'data/interim'/run_id; destination = root/'data/quarantine/near-duplicates'/run_id
    deadline = time.monotonic()+max_hours*3600
    metrics = Counter({key:0 for key in ('observed_records','fingerprinted_records',
                      'short_records_not_in_near_search','max_bucket_records','buckets_observed',
                      'unique_radius_candidates','lexical_near_relations',
                      'relations_with_number_or_condition_difference',
                      'records_in_potential_cross_split_components')})

    def report(state, **extra):
        atomic_json(work/'_status.json', dict(schema_version=VERSION, at=now(), pid=os.getpid(),
                    run_id=run_id, status=state, metrics=dict(metrics), config_sha256=config_sha,
                    source_kind=source_spec.kind,
                    corpus_sha256=cfg['corpus_sha256'], module_sha256=module_sha,
                    formal_R1=0, semantic_recall='not_measured', **extra))

    def check_deadline():
        if time.monotonic() >= deadline:
            raise TimeoutError('audit observation deadline; partial artifacts retained, no complete claim')
        if shutil.disk_usage(root).free < cfg['reserve_bytes']:
            raise OSError('audit disk reserve reached; partial artifacts retained')

    with lease(work/'_worker.lock'):
        if destination.exists() or (work/'_features.sqlite').exists():
            raise FileExistsError('prior audit state exists; preserve it and use explicit recovery or a fresh ID')
        if shutil.disk_usage(root).free < cfg['reserve_bytes']:
            raise OSError('audit disk reserve')
        db = sqlite3.connect(work/'_features.sqlite')
        db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA cache_size=-131072')
        db.execute('CREATE TABLE texts(n INTEGER PRIMARY KEY,cid TEXT UNIQUE,family TEXT,group_id TEXT,split TEXT,signature BLOB,tokens BLOB,protected TEXT)')
        db.execute('CREATE TABLE bands(band INTEGER,key INTEGER,n INTEGER)')
        try:
            source=source_spec.rows()
            try:
                for ordinal, row in enumerate(source):
                    if not all(row.get(k) for k in ('chunk_id','source_family','split_group_id','split','text')):
                        raise ValueError('incomplete corpus identity/split')
                    values = tokens(row['text']); features = shingles(values, 3)
                    value = signature(features) if len(features) >= cfg['min_features'] else None
                    if value is not None:
                        metrics['fingerprinted_records'] += 1
                        db.executemany('INSERT INTO bands VALUES(?,?,?)', [(band, band_value(value,band), ordinal) for band in range(4)])
                    else:
                        metrics['short_records_not_in_near_search'] += 1
                    db.execute('INSERT INTO texts VALUES(?,?,?,?,?,?,?,?)',
                               (ordinal,row['chunk_id'],row['source_family'],row['split_group_id'],row['split'],
                                value.to_bytes(8,'big') if value is not None else None,
                                zlib.compress(json.dumps(values,ensure_ascii=False).encode()),digest(protected_profile(row['text']))))
                    metrics['observed_records'] += 1
                    if metrics['observed_records'] % 10000 == 0:
                        db.commit(); report('fingerprinting_global_corpus'); check_deadline()
            finally:source.close()
            db.commit()
            if metrics['observed_records'] != frozen['index_eligible_chunks']:
                raise ValueError('corpus record coverage differs from manifest')
            db.execute('CREATE INDEX band_keys ON bands(band,key,n)'); db.commit()
            groups = Groups(metrics['observed_records']); owners = {}
            for n, family, group in db.execute('SELECT n,family,group_id FROM texts ORDER BY n'):
                for kind, key in [('family',family),('group',group)]:
                    label = (kind,key)
                    if label in owners:
                        groups.union(n, owners[label])
                    else:
                        owners[label] = n
            del owners

            @lru_cache(maxsize=8192)
            def values_for(n):
                cid, packed, protected = db.execute('SELECT cid,tokens,protected FROM texts WHERE n=?',(n,)).fetchone()
                return cid, shingles(json.loads(zlib.decompress(packed)),3), protected

            with (work/'_relations.jsonl').open('w') as edges:
                for band in range(4):
                    cursor = db.execute('SELECT b.key,t.n,t.signature FROM bands b JOIN texts t ON t.n=b.n WHERE b.band=? ORDER BY b.key,b.n',(band,))
                    for key, rows in groupby(cursor, key=lambda row:row[0]):
                        bucket = [(n,int.from_bytes(value,'big')) for _,n,value in rows]
                        metrics['max_bucket_records'] = max(metrics['max_bucket_records'],len(bucket))
                        metrics['buckets_observed'] += 1
                        for left, right, distance in band_pairs(bucket,band):
                            metrics['unique_radius_candidates'] += 1
                            a, aset, aprotected = values_for(left); b, bset, bprotected = values_for(right)
                            intersection = len(aset & bset); union = len(aset)+len(bset)-intersection
                            if union and intersection*100 >= threshold*union:
                                groups.union(left,right); metrics['lexical_near_relations'] += 1
                                different = aprotected != bprotected
                                metrics['relations_with_number_or_condition_difference'] += int(different)
                                edges.write(json.dumps(dict(left_chunk_id=a,right_chunk_id=b,hamming_distance=distance,
                                            intersection=intersection,union=union,number_or_condition_difference=different,
                                            relation='potential_shared_evidence_family_not_factual_equivalence'))+'\n')
                        if metrics['buckets_observed'] % 2000 == 0:
                            report('checking_global_radius_candidates', active_band=band); check_deadline()
                    report('band_complete', completed_bands=band+1); check_deadline()
            values_for.cache_clear()
            labels = {}; splits = {}; sizes = Counter()
            for n,cid,split in db.execute('SELECT n,cid,split FROM texts ORDER BY n'):
                component = groups.find(n)
                labels[component] = min(labels.get(component,cid),cid)
                splits.setdefault(component,set()).add(split); sizes[component] += 1
            with (work/'_cluster-members.jsonl').open('w') as writer:
                for n,cid,family,group,split in db.execute('SELECT n,cid,family,group_id,split FROM texts ORDER BY n'):
                    component = groups.find(n); conflict = len(splits[component]) > 1
                    metrics['records_in_potential_cross_split_components'] += int(conflict)
                    writer.write(json.dumps(dict(chunk_id=cid,source_family=family,original_split_group_id=group,
                                 original_split=split,lexical_family_cluster_id=digest([VERSION,labels[component]]),
                                 component_records=sizes[component],observed_splits=sorted(splits[component]),
                                 potential_cross_split=conflict))+'\n')
            metrics['components'] = len(splits)
            metrics['potential_cross_split_components'] = sum(len(s)>1 for s in splits.values())
            bindings=[dict(path=str(manifest.relative_to(root)),sha256=cfg['consumption_sha256']),
                dict(path=str(config_path.relative_to(root)),sha256=config_sha)]+source_spec.bindings
            unique={}
            for ref in bindings:
                if ref['path']in unique and unique[ref['path']]!=ref:raise ValueError('conflicting frozen audit dependencies')
                unique[ref['path']]=ref
            bindings=list(unique.values())
            for ref in bindings:
                path=(root/ref['path']).resolve();expected=ref['sha256']
                if not path.is_relative_to(root):raise ValueError('audit dependency outside project')
                if file_hash(path) != expected:
                    raise ValueError('input or implementation changed during audit')
            for path,expected in [(Path(__file__),module_sha)]+source_spec.code_bindings:
                if file_hash(path)!=expected:raise ValueError('source reader implementation changed during audit')
            destination.mkdir(parents=True)
            artifacts = []
            for source, name in [(work/'_relations.jsonl','relations.jsonl'),(work/'_cluster-members.jsonl','cluster-members.jsonl')]:
                target = destination/name; source.rename(target)
                artifacts.append(dict(path=str(target.relative_to(root)),sha256=file_hash(target)))
            result = dict(schema_version=VERSION, at=now(), run_id=run_id,status='lexical_audit_complete',
                          metrics=dict(metrics), **source_spec.description,corpus_sha256=cfg['corpus_sha256'],
                          consumption_sha256=cfg['consumption_sha256'],config_sha256=config_sha,module_sha256=module_sha,
                          consumption_path=cfg['consumption_path'],dependencies=bindings,
                          artifacts=artifacts, formal_R1=0,formal_R3=0,formal_R4=0,
                          radius_candidate_enumeration='all eligible records, all four bands, no candidate or recent-row cap',
                          semantic_recall='not_measured',jaccard_threshold=threshold/100,
                          scope='Lexical relation audit only. Short records are counted separately; translation/semantic '
                                'equivalence and factual correctness are unmeasured. Existing indices, source rights and '
                                'frozen splits are unchanged. Number/condition differences are not treated as equal facts. '
                                'Cluster sidecar proposes conservative cross-split review/remediation; it grants no purpose.')
            atomic_json(root/'data/manifests'/run_id/'consumption.json', result)
            report('lexical_audit_complete', artifacts=artifacts)
            return result
        except Exception as exc:
            report('audit_incomplete', error=type(exc).__name__+': '+str(exc))
            raise
        finally:
            db.close()
