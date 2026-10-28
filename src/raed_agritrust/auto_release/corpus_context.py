"""Read-only parent context sidecar for every actually indexed chunk.

Only published source spans are merged; gaps are never filled from raw data.
This does not create new knowledge rows or expand source permissions.
"""
import json
from pathlib import Path
import re
import shutil
import sqlite3

from ..acquisition import lease
from ..data_pipeline.contract import digest,file_hash,text_hash
from ..data_pipeline.inventory import atomic_json,now
from ..data_pipeline.store import Store
from .agris_metadata import local


def merge(rows):
    segments=[];ids=[]
    for row in sorted(rows,key=lambda r:(r['char_start'],r['char_end'])):
        a,b,text=row['char_start'],row['char_end'],row['text']
        if not 0<=a<b or b-a!=len(text)or text_hash(text)!=row['text_sha256']:raise ValueError('invalid context source span')
        ids.append(row['chunk_id'])
        if not segments or a>segments[-1]['end']:
            segments.append(dict(start=a,end=b,text=text));continue
        last=segments[-1];overlap=min(b,last['end'])-a
        if last['text'][a-last['start']:a-last['start']+overlap]!=text[:overlap]:raise ValueError('context overlap differs')
        if b>last['end']:last['text']+=text[overlap:];last['end']=b
    return segments,ids


def key(row):
    return digest([row.get(k)for k in ('record_id','doc_id','doc_version','source_id','source_hash','rights_decision_ref','split','split_group_id','consolidation_source_run')])


def build(root,run_id):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid context run ID')
    root=Path(root).resolve();pointer=root/'data/manifests/active-consolidated-index.json';ref=json.loads(pointer.read_text())
    if ref['run_id']!=run_id:raise ValueError('active corpus advanced before context build')
    mp=local(root,ref['consumption_path'])
    if file_hash(mp)!=ref['consumption_sha256']:raise ValueError('active corpus manifest changed')
    m=json.loads(mp.read_text());corpus=root/'data/processed/acquisition-release'/run_id/'knowledge_corpus.jsonl'
    if m.get('schema_version')!='consolidated-index-release-v1'or m.get('output_id')!=run_id or m.get('indexed_id_coverage')!=1.0:raise ValueError('context requires a completely published active corpus')
    if file_hash(corpus)!=m['corpus_sha256']:raise ValueError('context input corpus changed')
    out_id=run_id+'-contexts';work=root/'data/interim'/out_id;dest=root/'data/processed/context-release'/out_id;manifest=root/'data/manifests'/out_id/'consumption.json'
    with lease(work/'_worker.lock'):
        if dest.exists()or manifest.exists():raise FileExistsError('immutable corpus contexts already exist')
        if shutil.disk_usage(root).free<100*1024**3:raise OSError('context build disk reserve')
        module_sha=file_hash(Path(__file__))
        parts=sqlite3.connect(work/'_parts.sqlite');parts.execute('PRAGMA journal_mode=OFF');parts.execute('PRAGMA cache_size=-131072');parts.execute('CREATE TABLE spans(pkey TEXT,start INTEGER,offset INTEGER,bytes INTEGER,cid TEXT UNIQUE)')
        n=0
        with corpus.open('rb')as handle:
            while True:
                offset=handle.tell();line=handle.readline()
                if not line:break
                row=json.loads(line);parts.execute('INSERT INTO spans VALUES(?,?,?,?,?)',(key(row),row['char_start'],offset,len(line),row['chunk_id']));n+=1
                if n%100000==0:parts.commit();print('context spans',n,flush=True)
        if n!=m['index_eligible_chunks']:raise ValueError('context input count mismatch')
        parts.execute('CREATE INDEX parent_spans ON spans(pkey,start)');parts.commit()
        staging=work/'_release';staging.mkdir();db=sqlite3.connect((staging/'contexts.sqlite').resolve().as_uri(),uri=True);db.executescript('CREATE TABLE contexts(id TEXT PRIMARY KEY,payload BLOB NOT NULL);CREATE TABLE members(cid TEXT PRIMARY KEY,context_id TEXT NOT NULL);')
        parents=0;complete=0;partial=0;covered=0;members=0
        with corpus.open('rb')as handle:
            for pkey, in parts.execute('SELECT DISTINCT pkey FROM spans ORDER BY pkey'):
                rows=[]
                for offset,size,cid in parts.execute('SELECT offset,bytes,cid FROM spans WHERE pkey=? ORDER BY start',(pkey,)):
                    handle.seek(offset);row=json.loads(handle.read(size))
                    if key(row)!=pkey or row['chunk_id']!=cid:raise ValueError('context grouping pointer mismatch')
                    rows.append(row)
                segments,ids=merge(rows);first=rows[0]
                is_complete=len(segments)==1 and segments[0]['start']==0 and text_hash(segments[0]['text'])==first['doc_version']
                payload={k:first.get(k)for k in ('record_id','doc_id','doc_version','source_id','source_hash','rights_decision_ref','source_attribution','license','license_scope','evidence_level','split')}
                payload.update(schema_version='indexed-parent-context-v1',source_complete=is_complete,
                               parent_chars=first.get('boundary_repair',{}).get('approved_parent_chars'),segments=segments,chunk_ids=ids,
                               covered_chars=sum(s['end']-s['start']for s in segments),
                               scope='Only actually indexed source characters. Missing intervals remain gaps; no raw-source expansion or new knowledge count.')
                db.execute('INSERT INTO contexts VALUES(?,?)',(pkey,Store.pack(payload)))
                db.executemany('INSERT INTO members VALUES(?,?)',[(cid,pkey)for cid in ids])
                parents+=1;complete+=int(is_complete);partial+=int(not is_complete);covered+=payload['covered_chars'];members+=len(ids)
                if parents%10000==0:db.commit();print('context parents',parents,flush=True)
        db.commit()
        if members!=n or db.execute('SELECT count(*)FROM members m LEFT JOIN contexts c ON c.id=m.context_id WHERE c.id IS NULL').fetchone()[0]:raise ValueError('context member coverage incomplete')
        # Independent member comparison with the physical active lookup IDs.
        lookup=root/'data/processed/acquisition-release'/run_id/'lookup.sqlite'
        if file_hash(lookup)!=m['lookup_sha256']:raise ValueError('active lookup changed')
        db.execute('ATTACH DATABASE ? AS original',(lookup.resolve().as_uri()+'?mode=ro',))
        if db.execute('SELECT count(*)FROM(SELECT id FROM original.chunks EXCEPT SELECT cid FROM main.members)').fetchone()[0]or db.execute('SELECT count(*)FROM(SELECT cid FROM main.members EXCEPT SELECT id FROM original.chunks)').fetchone()[0]:raise ValueError('context members differ from actual active IDs')
        db.close();parts.close()
        if file_hash(corpus)!=m['corpus_sha256']or file_hash(lookup)!=m['lookup_sha256']or file_hash(mp)!=ref['consumption_sha256']or file_hash(Path(__file__))!=module_sha:raise ValueError('context source/code changed during build')
        result=dict(schema_version='indexed-parent-context-release-v1',at=now(),run_id=run_id,output_id=out_id,status='ready',
                    chunks=n,parent_contexts=parents,complete_source_contexts=complete,partial_source_contexts=partial,covered_chars=covered,
                    corpus_sha256=m['corpus_sha256'],lookup_sha256=m['lookup_sha256'],consumption_sha256=ref['consumption_sha256'],
                    database_path=str((dest/'contexts.sqlite').relative_to(root)),database_sha256=file_hash(staging/'contexts.sqlite'),
                    full_actual_chunk_id_coverage=True,source_spans_and_overlaps_checked=True,module_sha256=module_sha,formal_R1=0,
                    scope='Derived context reader over the actual active corpus; not additional knowledge or new source permission.')
        atomic_json(staging/'consumption.json',result);dest.parent.mkdir(parents=True,exist_ok=True);staging.rename(dest);atomic_json(manifest,result)
        with lease(root/'data/interim/consolidated-index-activation/_worker.lock'):
            if json.loads(pointer.read_text())!=ref:raise ValueError('active corpus advanced; refusing to activate stale contexts')
            atomic_json(root/'data/manifests/active-corpus-context.json',dict(run_id=run_id,consumption_path=str(manifest.relative_to(root)),consumption_sha256=file_hash(manifest)))
        return result
