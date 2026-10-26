"""Lossless CGSpace metadata catalog. Never count metadata entries as R1.

Live pagination may repeat or change an item. Every page/ordinal occurrence
and every distinct item JSON version is preserved instead of overwriting it.
"""
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from .data_pipeline.contract import digest,file_hash


def recovery_sources(original, recoveries):
    """Allow retries of the same catalog requests, never relaxed rights/hash caps."""
    originals={o['object_id']:o for o in original['objects']}
    for plan in recoveries:
        if (plan.get('recovery_of')!={'run_id':original['run_id'],'plan_sha256':digest(original)}
                or plan['spend_cap']!=0 or plan['allowed_hosts']!=original['allowed_hosts']
                or plan['max_attempts']>original['max_attempts']
                or plan['max_transfer_bytes']>original['max_transfer_bytes']
                or plan['min_interval_seconds']<original['min_interval_seconds']):
            raise ValueError('recovery must preserve original source scope and limits')
        seen=set()
        for spec in plan['objects']:
            oid=spec['object_id'];previous=originals.get(oid)
            if not previous or oid in seen:raise ValueError('unknown or duplicate recovery object')
            seen.add(oid)
            core=lambda o:{k:v for k,v in o.items() if k not in ('path','dataset','recovery_attempt_evidence')}
            path=Path(spec['path'])
            if (core(previous)!=core(spec) or spec['path']==previous['path']
                    or path.is_absolute() or '..' in path.parts or not spec['path'].startswith('data/raw/')):
                raise ValueError('recovery object changes original request/rights/validation')
    return [original]+list(recoveries)


def connect(path,plan_hash):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''
      CREATE TABLE IF NOT EXISTS binding(plan_hash TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS pages(page INTEGER PRIMARY KEY,path TEXT,sha256 TEXT,
        observed_total INTEGER,items INTEGER);
      CREATE TABLE IF NOT EXISTS items(uuid TEXT,sha256 TEXT,payload TEXT,
        PRIMARY KEY(uuid,sha256));
      CREATE TABLE IF NOT EXISTS occurrences(page INTEGER,ordinal INTEGER,uuid TEXT,sha256 TEXT,
        PRIMARY KEY(page,ordinal));
      CREATE TABLE IF NOT EXISTS metadata(uuid TEXT,sha256 TEXT,field TEXT,ordinal INTEGER,value TEXT,
        PRIMARY KEY(uuid,sha256,field,ordinal));
      CREATE INDEX IF NOT EXISTS field_values ON metadata(field,value);
    ''')
    old=db.execute('SELECT plan_hash FROM binding').fetchone()
    if old and old[0]!=plan_hash:
        db.close();raise ValueError('catalog plan changed')
    db.execute('INSERT OR IGNORE INTO binding VALUES (?)',(plan_hash,));db.commit()
    return db


def consume_page(db,path,relative,expected_sha256,page_number):
    path=Path(path)
    if path.stat().st_size>8*2**20:raise ValueError('catalog page size budget exceeded')
    if file_hash(path)!=expected_sha256:raise ValueError('catalog raw source drift')
    existing=db.execute('SELECT sha256 FROM pages WHERE page=?',(page_number,)).fetchone()
    if existing:
        if existing[0]!=expected_sha256:raise ValueError('consumed page changed')
        return False
    payload=json.loads(path.read_text(encoding='utf-8'))
    result=payload['_embedded']['searchResult'];page=result['page']
    hits=result.get('_embedded',{}).get('objects',[])
    if page['number']!=page_number or page['size']!=100 or len(hits)>100:
        raise ValueError('catalog pagination schema mismatch')
    if len(hits)>page['totalElements']:raise ValueError('invalid catalog total count')
    # Parsing an entire page precedes its one atomic transaction.
    rows=[]
    for ordinal,hit in enumerate(hits):
        item=hit['_embedded']['indexableObject'];uuid=item['uuid']
        if item.get('type')!='item' or not re.fullmatch('[0-9a-f-]{36}',uuid) or not isinstance(item.get('metadata'),dict):
            raise ValueError('unknown item identity/metadata schema')
        fields=[]
        for field,values in item['metadata'].items():
            if not isinstance(values,list):raise ValueError('metadata values must be an array')
            for n,value in enumerate(values):
                if not isinstance(value.get('value'),str):raise ValueError('metadata value must be text')
                fields.append((field,n,value['value']))
        rows.append((ordinal,item,uuid,digest(item),fields))
    with db:
        db.execute('INSERT INTO pages VALUES (?,?,?,?,?)',(page_number,relative,expected_sha256,page['totalElements'],len(hits)))
        for ordinal,item,uuid,sha,fields in rows:
            db.execute('INSERT OR IGNORE INTO items VALUES (?,?,?)',(uuid,sha,json.dumps(item,ensure_ascii=False)))
            db.execute('INSERT INTO occurrences VALUES (?,?,?,?)',(page_number,ordinal,uuid,sha))
            db.executemany('INSERT OR IGNORE INTO metadata VALUES (?,?,?,?,?)',[(uuid,sha,*f) for f in fields])
    return True


def summary(db,expected_pages,initial_items):
    pages=db.execute('SELECT COUNT(*) FROM pages').fetchone()[0]
    occurrences=db.execute('SELECT COUNT(*) FROM occurrences').fetchone()[0]
    items=db.execute('SELECT COUNT(DISTINCT uuid) FROM items').fetchone()[0]
    versions=db.execute('SELECT COUNT(*) FROM items').fetchone()[0]
    totals=[r[0] for r in db.execute('SELECT DISTINCT observed_total FROM pages ORDER BY observed_total')]
    return dict(schema_version='cgspace-catalog-consumption-v1',
        status='all_selected_pages_parsed_metadata_only' if pages==expected_pages else 'partial_metadata_only',
        normalized_pages=pages,expected_pages=expected_pages,metadata_items=items,item_versions=versions,
        page_occurrences=occurrences,repeated_occurrences=occurrences-items,
        changed_items=db.execute('SELECT COUNT(*) FROM (SELECT uuid FROM items GROUP BY uuid HAVING COUNT(*)>1)').fetchone()[0],
        initial_advertised_items=initial_items,observed_live_totals=totals,
        unique_matches_initial_count=items==initial_items,
        license_distribution={k:v for k,v in db.execute("SELECT value,COUNT(DISTINCT uuid) FROM metadata WHERE field='dcterms.license' GROUP BY value")},
        formal_R1=0,formal_R3=0,formal_R4=0,
        scope='Public item metadata, not article body. Live pagination lacks a transactional snapshot; count equality alone does not prove all items covered.')


def selected_items(db,*,exclude=(),types=()):
    """Every item version must agree on CC BY 4.0 before attachment discovery."""
    excluded=set(exclude)
    for uuid, in db.execute('SELECT DISTINCT uuid FROM items ORDER BY uuid'):
        if uuid in excluded:continue
        item=None;unanimous=True
        for payload, in db.execute('SELECT payload FROM items WHERE uuid=? ORDER BY sha256',(uuid,)):
            version=json.loads(payload)
            if [v['value'] for v in version['metadata'].get('dcterms.license',[])]!=['CC-BY-4.0']:
                unanimous=False;break
            if item is None:item=version
        if not unanimous or item is None:continue
        if types and not set(types)&{v['value'] for v in item['metadata'].get('dcterms.type',[])}:continue
        yield item
