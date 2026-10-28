"""Immutable boundary-only replacement of a fully covered AGRIS leaf cohort."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shutil
import sqlite3
import xml.etree.ElementTree as ET

from ..acquisition import lease
from ..data_pipeline.contract import digest, file_hash, normalize, text_hash
from ..data_pipeline.inventory import atomic_json, now
from ..data_pipeline.store import Store
from .abstract_boundaries import VERSION, VARIABLE, repair
from .agris_metadata import local
from .index_v2 import build_sharded_index, ShardedBM25Index


def reference_audit(root, original, revised):
    """Independently compare every revised span with the actual source XML.

    No use of complete_parent/ranges/repair in this verifier. Coverage is
    checked in original coordinates, alongside all inherited fixed fields.
    """
    parents = defaultdict(list)
    for row in original:
        parents[(row['record_id'], row['doc_version'])].append(row)
    source_hashes, raw_parents = {}, {}
    for members in parents.values():
        ref = members[0]
        loc = ref['upstream_locator']
        path = local(root, loc['path'])
        if path not in source_hashes:
            source_hashes[path] = file_hash(path)
        if source_hashes[path] != ref['source_hash']:
            raise ValueError('original XML version changed')
        ordinal = -1
        with path.open('rb') as handle:
            for _, elem in ET.iterparse(handle, events=('end',)):
                if elem.tag != '{http://purl.org/dc/dcmitype/}BibliographicResource':
                    continue
                ordinal += 1
                if ordinal != loc['position']:
                    elem.clear()
                    continue
                if elem.get('{http://www.w3.org/XML/1998/namespace}id') != loc['upstream_id']:
                    raise ValueError('source XML record position/identity mismatch')
                titles, abstracts = [], []
                for child in elem.iter():
                    if child.tag not in ('{http://purl.org/dc/elements/1.1/}title',
                                        '{http://purl.org/dc/terms/}title',
                                        '{http://purl.org/dc/elements/1.1/}description',
                                        '{http://purl.org/dc/terms/}description'):
                        continue
                    value = ''.join(child.itertext()).strip()
                    if value:
                        (titles if child.tag.endswith('}title') else abstracts).append(value)
                text = normalize('\n\n'.join(titles[:1] + abstracts))
                if text_hash(text) != ref['doc_version']:
                    raise ValueError('full XML title/abstract differs from frozen parent')
                raw_parents[(ref['record_id'], ref['doc_version'])] = text
                break
        if (ref['record_id'], ref['doc_version']) not in raw_parents:
            raise ValueError('XML source record missing')
    new_groups = defaultdict(list)
    for row in revised:
        key = (row['record_id'], row['doc_version'])
        if key not in parents:
            raise ValueError('new unapproved source parent')
        text = raw_parents[key]
        a, b = row['char_start'], row['char_end']
        if (not 0 <= a < b <= len(text) or text[a:b] != row['text']
                or text_hash(row['text']) != row['text_sha256'] or b-a > 2000):
            raise ValueError('revised abstract span differs from original XML')
        if row['chunker_version'] != VERSION or row['chunk_id'] != digest(
                [row['doc_id'], row['doc_version'], VERSION, a, b, row['text_sha256']]):
            raise ValueError('revised chunk identity/version mismatch')
        expected_fixed = {k:v for k,v in parents[key][0].items() if k not in VARIABLE}
        added = {'boundary_repair', 'content_completeness'}
        if {k:v for k,v in row.items() if k not in VARIABLE | added} != expected_fixed:
            raise ValueError('source rights or frozen metadata changed')
        lineage = row['boundary_repair']
        if (lineage['original_chunk_ids'] != sorted(r['chunk_id']for r in parents[key])
                or lineage['original_quality_refs'] != sorted({r['quality_decision_ref']for r in parents[key]})
                or lineage['approved_parent_sha256'] != row['doc_version']
                or lineage['approved_parent_chars'] != len(text)
                or lineage['no_new_source_characters'] is not True or lineage['version'] != VERSION):
            raise ValueError('boundary lineage changed')
        expected_completeness='complete_title_and_abstract' if (a,b)==(0,len(text)) else 'parent_fragment'
        if (row['content_completeness']!=expected_completeness or row['oversize'] is not False
                or row['position']!=dict(coordinate_system='normalized_content_text_unicode_characters',
                                         section=0,paragraph=text[:a].count('\n\n'))
                or row['quality_decision_ref']!=digest(dict(boundary_repair=lineage,start=a,end=b,
                                                         decision='approved_coverage_preserved_boundary_only'))):
            raise ValueError('boundary quality or completeness declaration mismatch')
        if len(text)<=2000 and (a,b)!=(0,len(text)):
            raise ValueError('short abstract unnecessarily split')
        if b<len(text) and not re.search(r'[.!?。！？][”’\"\']*\s*$|\n[ \t]*\n$', text[:b]):
            raise ValueError('revised boundary cuts a sentence')
        new_groups[key].append((a,b))
    if set(new_groups)!=set(parents):
        raise ValueError('revised parent coverage missing')
    for key, spans in new_groups.items():
        cursor = 0
        for a,b in sorted(spans):
            if a!=cursor:
                raise ValueError('revised overlap or coverage gap')
            cursor=b
        if cursor!=len(raw_parents[key]):
            raise ValueError('revised end of abstract missing')
        # Every source character must already have occurred in approved input.
        coverage=bytearray(cursor)
        for row in parents[key]:
            a,b=row['char_start'],row['char_end']
            if (type(a)is not int or type(b)is not int or not 0<=a<b<=cursor
                    or b-a!=len(row['text']) or raw_parents[key][a:b]!=row['text'] or text_hash(row['text'])!=row['text_sha256']
                    or row['chunk_id']!=digest([row['doc_id'],row['doc_version'],row['chunker_version'],a,b,row['text_sha256']])):
                raise ValueError('old approved span differs from XML')
            coverage[a:b]=b'1'*(b-a)
        if 0 in coverage:
            raise ValueError('unapproved source extension')
    for path,sha in source_hashes.items():
        if file_hash(path)!=sha:
            raise ValueError('source changed during boundary audit')
    return dict(schema_version='agris-boundary-source-reference-audit-v1',status='passed',
                at=now(),original_chunks=len(original),revised_chunks=len(revised),
                complete_parents=len(parents),source_files_checked=len(source_hashes),
                original_source_characters_unchanged=True,approved_coverage_only=True,
                source_rights_and_frozen_metadata_preserved=True,nonoverlapping_full_parent_coverage=True,
                source_hashes={str(p.relative_to(root)):s for p,s in source_hashes.items()},
                formal_R1=0,scope='Boundary/source integrity only; not semantic or factual acceptance.')


def release(root, config_path, output_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not config_path.is_relative_to(root):
        raise ValueError('repair config must remain in the private workspace')
    cfg=json.loads(config_path.read_text())
    if cfg['schema_version']!='agris-boundary-repair-config-v1' or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',output_id):
        raise ValueError('invalid abstract repair config/id')
    work=root/'data/interim'/output_id
    destination=root/'data/processed/acquisition-release'/output_id
    manifest_path=root/'data/manifests'/output_id/'consumption.json'
    with lease(work/'_worker.lock'):
        audit_path=local(root,cfg['audit_path'])
        if destination.exists() or manifest_path.exists() or audit_path.exists():
            raise FileExistsError('immutable repaired release exists')
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:
            raise OSError('abstract repair disk reserve')
        ref=cfg['input'];source=local(root,ref['path']);manifest=local(root,ref['consumption_path'])
        bindings={source:ref['sha256'],manifest:ref['consumption_sha256'],
                  config_path:file_hash(config_path),Path(__file__):file_hash(Path(__file__)),
                  Path(__file__).with_name('abstract_boundaries.py'):file_hash(Path(__file__).with_name('abstract_boundaries.py'))}
        for path,sha in bindings.items():
            if file_hash(path)!=sha:raise ValueError('frozen repair input changed')
        old=json.loads(manifest.read_text())
        if (old['schema_version']!='agris-metadata-index-release-v1'
                or old['output_id']!=ref['run_id'] or old['corpus_sha256']!=ref['sha256']
                or old['indexed_id_coverage']!=1.0):
            raise ValueError('input is not a complete approved AGRIS index')
        # This leaf repair is explicitly bounded, not a million-row in-memory job.
        if source.stat().st_size>64*1024*1024:
            raise ValueError('repair leaf requires a separately designed streaming plan above 64 MiB')
        with source.open(encoding='utf-8')as handle:
            original=[json.loads(line)for line in handle]
        if len(original)!=old['index_eligible_chunks']:raise ValueError('old leaf count changed')
        revised=repair(original);audit=reference_audit(root,original,revised)
        staging=work/'_release';staging.mkdir()
        corpus=staging/'knowledge_corpus.jsonl';lookup=sqlite3.connect(staging/'lookup.sqlite')
        lookup.execute('CREATE TABLE chunks(id TEXT PRIMARY KEY,payload BLOB NOT NULL)')
        with corpus.open('w',encoding='utf-8')as out:
            for row in revised:
                out.write(json.dumps(row,ensure_ascii=False)+'\n')
                lookup.execute('INSERT INTO chunks VALUES(?,?)',(row['chunk_id'],Store.pack(row)))
        lookup.commit();lookup.close();sha=file_hash(corpus)
        build_sharded_index(corpus,staging/'index',corpus_sha256=sha,n_shards=cfg['index_shards'])
        index=ShardedBM25Index(staging/'index')
        try:
            ids={r['chunk_id']for r in revised}
            if {cid for db in index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')}!=ids:
                raise ValueError('repaired index ID coverage mismatch')
            smoke=[dict(chunk_id=h.chunk_id,score=h.score)for h in index.search('Opuntia concentrations',top_k=5)]
        finally:index.close()
        audit.update(corpus_sha256=sha,input_corpus_sha256=ref['sha256'],run_id=output_id)
        atomic_json(audit_path,audit)
        result=dict(schema_version='agris-metadata-index-release-v1',at=now(),status='partial_ready',
                    output_id=output_id,supersedes=[ref['run_id']],base_run=ref['run_id'],
                    input=ref,config_sha256=bindings[config_path],corpus_sha256=sha,
                    implementation_sha256={str(p.relative_to(root)):s for p,s in bindings.items()
                                           if p.suffix=='.py'},
                    lookup_sha256=file_hash(staging/'lookup.sqlite'),index_eligible_chunks=len(revised),
                    indexed_id_coverage=1.0,boundary_reference_audit_path=cfg['audit_path'],
                    boundary_reference_audit_sha256=file_hash(audit_path),boundary_version=VERSION,
                    original_chunks=len(original),complete_parents=audit['complete_parents'],
                    split_counts=dict(Counter(r['split']for r in revised)),loader_smoke_hits=smoke,
                    formal_R1=0,formal_R3=0,formal_R4=0,train=0,distillation_generated=0,
                    scope='Boundary-only replacement of approved AGRIS metadata; original rights/splits preserved. No linked thesis full text, new usage permission or factual acceptance.')
        for path,bound in bindings.items():
            if file_hash(path)!=bound:raise ValueError('repair input or implementation changed before publication')
        atomic_json(staging/'consumption.json',result)
        destination.parent.mkdir(parents=True,exist_ok=True);staging.rename(destination)
        atomic_json(manifest_path,result)
        return result


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd())
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output-id',required=True)
    args=parser.parse_args()
    print(json.dumps(release(args.root,args.config,args.output_id),ensure_ascii=False,indent=2))
