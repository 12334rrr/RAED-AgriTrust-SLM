"""Lossless FAOSTAT CSV tables, separate from the document knowledge contract.

All source fields are TEXT to retain codes, units, flags, precision and missing
values. Row numbers refer to logical CSV records, including quoted multiline
fields, rather than physical line numbers. These rows never count toward R1.
"""
from decimal import Decimal, InvalidOperation
import csv
import hashlib
from io import TextIOWrapper
import json
from pathlib import Path
import re
import shutil
import sqlite3
import zipfile

from .archives import zip_members
from .data_pipeline.contract import file_hash
from .data_pipeline.inventory import atomic_json, now


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def build_table(path, destination, *, expanded_max, reserve_bytes=0, progress=None, encodings=None):
    """Atomically publish one whole archive, never a partial record sample."""
    path, destination = Path(path), Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix('.sqlite.part')
    if partial.exists():
        partial.unlink()  # Owned unpublished scratch; raw input remains unchanged.
    db = sqlite3.connect(partial)
    db.execute('PRAGMA journal_mode=OFF')
    db.execute('PRAGMA synchronous=OFF')
    db.execute('CREATE TABLE members(name TEXT PRIMARY KEY, table_name TEXT, headers TEXT, rows INTEGER)')
    db.execute('CREATE TABLE provenance(key TEXT PRIMARY KEY, value TEXT)')
    summary = {'schema_version':'faostat-table-v1', 'source_sha256':file_hash(path),
               'source_path':str(path), 'members':[], 'rows':0, 'observation_rows':0, 'invalid_numeric_values':0,
               'formal_R1':0, 'usage_status':'quarantine_pending_dataset_specific_rights',
               'typed_role':'statistical_observations_not_document_chunks'}
    try:
        with zipfile.ZipFile(path) as archive:
            members = zip_members(archive, expanded_max)
            csvs = [info for info in members if not info.is_dir() and info.filename.lower().endswith('.csv')]
            if not csvs:
                raise ValueError('FAOSTAT archive has no CSV member')
            total_bytes = sum(info.file_size for info in csvs)
            processed_bytes = 0
            for index, info in enumerate(csvs):
                table = 'data_' + str(index)
                count = 0
                encoding=(encodings or {}).get(info.filename,'utf-8-sig')
                if encoding not in ('utf-8-sig','cp1252'):
                    raise ValueError('unsupported explicitly reviewed encoding')
                with archive.open(info) as binary, TextIOWrapper(binary, encoding=encoding, newline='') as text:
                    if progress:
                        progress({'member': info.filename, 'rows': summary['rows'], 'phase': 'normalizing',
                                  'bytes': processed_bytes, 'total_bytes': total_bytes})
                    reader = csv.reader(text, strict=True)
                    headers = next(reader, [])
                    if not headers or len(headers)>150 or any('\x00' in h for h in headers):
                        raise ValueError('invalid CSV columns')
                    # Publisher codebooks may repeat a header. Preserve every
                    # ordinal and raw label, using neutral internal SQL names.
                    direct=(len(set(headers))==len(headers) and all(headers) and '_record_number' not in headers)
                    columns=headers if direct else ['_column_'+str(i) for i in range(len(headers))]
                    db.execute('CREATE TABLE '+table+' (_record_number INTEGER PRIMARY KEY, '+
                               ','.join(quoted(h)+' TEXT NOT NULL' for h in columns)+')')
                    insert = 'INSERT INTO '+table+' VALUES ('+','.join('?' for _ in range(len(headers)+1))+')'
                    value_index = headers.index('Value') if headers.count('Value')==1 else None
                    batch = []
                    for count, row in enumerate(reader, 1):
                        if len(row)!=len(headers) or any('\x00' in cell for cell in row):
                            raise ValueError('CSV record width or NUL mismatch at '+str(count))
                        if value_index is not None and row[value_index].strip():
                            try:
                                value=Decimal(row[value_index])
                                if not value.is_finite():raise InvalidOperation
                            except InvalidOperation:
                                summary['invalid_numeric_values'] += 1
                        batch.append((count,*row))
                        if len(batch)>=10000:
                            if shutil.disk_usage(destination.parent).free<reserve_bytes+128*2**20:
                                raise OSError('statistics disk reserve boundary')
                            db.executemany(insert,batch);db.commit();batch=[]
                            if progress:
                                progress({'member': info.filename, 'rows': summary['rows'] + count, 'phase': 'normalizing',
                                          'bytes': processed_bytes + binary.tell(), 'total_bytes': total_bytes})
                    if batch:db.executemany(insert,batch)
                db.execute('INSERT INTO members VALUES (?,?,?,?)',(info.filename,table,json.dumps(headers,ensure_ascii=False),count))
                # Exact filter query, with all original dimensions available.
                filter_columns=[columns[headers.index(h)] for h in ('Area','Item','Element','Year') if headers.count(h)==1]
                if filter_columns:
                    db.execute('CREATE INDEX filter_'+str(index)+' ON '+table+' ('+','.join(map(quoted,filter_columns))+')')
                observations=headers.count('Value')==1
                summary['members'].append({'name':info.filename,'table':table,'headers':headers,'rows':count,
                                           'internal_columns':columns,'encoding':encoding,
                                           'role':'observations' if observations else 'codebook_or_metadata'})
                summary['rows'] += count
                processed_bytes += info.file_size
                if observations:summary['observation_rows'] += count
                db.commit()
                if progress:
                    progress({'member': info.filename, 'rows': summary['rows'], 'phase': 'normalizing',
                              'bytes': processed_bytes, 'total_bytes': total_bytes})
        db.executemany('INSERT INTO provenance VALUES (?,?)',[(k,json.dumps(v,ensure_ascii=False)) for k,v in summary.items()])
        db.commit()
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise ValueError('statistics SQLite integrity check failed')
        db.close()
        partial.replace(destination)
        summary.update(at=now(), database=str(destination), database_bytes=destination.stat().st_size,
                       database_sha256=file_hash(destination), status='normalized_quarantined')
        return summary
    except BaseException:
        db.close()
        raise


def query_table(database, *, filters, limit=10, observations_only=False):
    if not 1<=limit<=100:
        raise ValueError('query limit outside 1..100')
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as db:
        result=[]
        for member,table,header_json,_ in db.execute('SELECT * FROM members'):
            headers=json.loads(header_json)
            if not re.fullmatch(r'data_\d+',table):raise ValueError('invalid table identifier')
            if observations_only and headers.count('Value') != 1:continue
            if any(headers.count(k)!=1 for k in filters):continue
            columns=[r[1] for r in db.execute('PRAGMA table_info('+table+')')][1:]
            sql='SELECT * FROM '+table
            if filters:sql+=' WHERE '+' AND '.join(quoted(columns[headers.index(k)])+'=?' for k in filters)
            sql+=' LIMIT ?'
            for row in db.execute(sql,(*filters.values(),limit-len(result))):
                record={'member':member,'record_number':row[0], 'fields':{k:v for k,v in zip(headers,row[1:]) if headers.count(k)==1}}
                if len(set(headers))!=len(headers):
                    record['fields_by_position']=[{'column':i,'header':h,'value':v} for i,(h,v) in enumerate(zip(headers,row[1:]))]
                result.append(record)
            if len(result)>=limit:break
        provenance={k:json.loads(v) for k,v in db.execute('SELECT * FROM provenance')}
        provenance['observation_rows']=sum(n for h,n in db.execute('SELECT headers,rows FROM members') if json.loads(h).count('Value')==1)
        provenance['aggregation_revision']='statistical-value-column-v2'
    return {'records':result,'provenance':provenance,'formal_R1':0,
            'notice':'Statistics preserve flags/notes; downstream rights pending. Not agronomic advice.'}
