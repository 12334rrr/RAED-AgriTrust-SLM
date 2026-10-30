"""Verify all active parsed candidates and lossless reading spans locally."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import zlib

from raed_agritrust.dashboard.wiki import _active
from raed_agritrust.data_pipeline.contract import file_hash, text_hash
from raed_agritrust.data_pipeline.inventory import now
from raed_agritrust.data_pipeline.reading_units import units, VERSION


def audit(root, output):
    root=root.resolve();output=output.resolve()
    if not output.is_relative_to(root/'docs/research'):
        raise ValueError('audit output must be a private repository research report')
    if output.exists():raise FileExistsError('immutable audit output exists')
    ref, manifest, path = _active(root)
    counts=Counter();lengths=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True))as db:
        for cid,language,source_chars,parsed_chars,blob in db.execute('SELECT id,language,source_chars,parsed_chars,payload FROM records ORDER BY rowid'):
            inflater=zlib.decompressobj();raw=inflater.decompress(blob,64*1024*1024+1)
            if len(raw)>64*1024*1024 or not inflater.eof:raise ValueError('record exceeds frozen inspection size')
            row=json.loads(raw);parsed=row['parsed'];text=parsed['text']
            if (row['record_id']!=cid or row['language']!=language or len(row['source_text'])!=source_chars
                or len(text)!=parsed_chars or text_hash(text)!=parsed['text_sha256']
                or text_hash(row['source_text'])!=parsed['source_text_sha256']
                or ''.join(s['text']for s in parsed['segments'])!=text):
                raise ValueError('frozen parsed identity, hash or segment mismatch')
            cursor=0;pieces=[];n=0
            for unit in units(text):
                if unit['start']!=cursor or not cursor<unit['end']<=len(text)or unit['text']!=text[cursor:unit['end']]:
                    raise ValueError('reading span gap, clipping or mismatch')
                cursor=unit['end'];pieces.append(unit['text']);n+=1
                counts[unit['boundary']]+=1
            if cursor!=len(text)or ''.join(pieces)!=text:raise ValueError('reading characters lost')
            counts['records']+=1;counts[language+'_records']+=1;counts['reading_units']+=n
            counts['parsed_chars']+=len(text);counts['source_chars']+=source_chars;lengths.append(n)
    if counts['records']!=manifest['counts']['parsed_records']or counts['parsed_chars']!=manifest['counts']['parsed_chars']:
        raise ValueError('frozen release denominator mismatch')
    if file_hash(path)!=manifest['database_sha256']:raise ValueError('database changed during audit')
    fresh=_active(root)
    if fresh[0]!=ref:raise ValueError('active version changed during audit')
    result=dict(schema_version='wiki-reading-character-audit-v1',at=now(),status='passed',run_id=ref['run_id'],
                reading_version=VERSION,counts=dict(counts),max_units_per_record=max(lengths,default=0),
                every_parsed_character_preserved=True,source_ref=ref,database_sha256=manifest['database_sha256'],
                implementation_sha256={p:file_hash(root/p)for p in ['scripts/audit_wiki_reading.py','src/raed_agritrust/data_pipeline/reading_units.py']},
                formal_R1=0,scope='All selected parsed candidates; exact character preservation, not semantic sentence accuracy, template expansion, source completeness or purpose approval.')
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8')as handle:json.dump(result,handle,ensure_ascii=False,sort_keys=True,indent=2);handle.write('\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd());parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();print(json.dumps(audit(args.root,args.output),ensure_ascii=False,indent=2))
