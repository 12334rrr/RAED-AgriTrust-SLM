"""Reparse every frozen selected Wikipedia parent into an inspectable sidecar."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import sqlite3
from types import SimpleNamespace

from ..acquisition import lease
from .contract import digest, file_hash, text_hash
from .inventory import atomic_json, now
from .pipeline import final_record
from .store import Store
from .wiki_plaintext import parse, VERSION


def run(root,config_path,run_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not config_path.is_relative_to(root)or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('private local config and safe run ID required')
    cfg=json.loads(config_path.read_text());work=root/'data/interim'/run_id
    if cfg['schema_version']!='wiki-structured-parse-config-v1':raise ValueError('invalid wiki parse config')
    target=root/'data/quarantine/wiki-parsed'/run_id;manifest=root/'data/manifests'/run_id/'consumption.json'
    with lease(work/'_worker.lock'):
        if target.exists()or manifest.exists():raise FileExistsError('immutable wiki parse exists')
        if shutil.disk_usage(root).free<cfg['reserve_bytes']:raise OSError('wiki parse disk reserve')
        staging=work/'_parsed';staging.mkdir()
        db=sqlite3.connect(staging/'records.sqlite');db.execute('CREATE TABLE records(id TEXT PRIMARY KEY,language TEXT,title TEXT,source_chars INTEGER,parsed_chars INTEGER,templates INTEGER,tables INTEGER,state TEXT,payload BLOB)')
        counts=Counter();issues=Counter();bindings={config_path:file_hash(config_path),Path(__file__):file_hash(Path(__file__)),Path(__file__).with_name('wiki_plaintext.py'):file_hash(Path(__file__).with_name('wiki_plaintext.py'))}
        import mwparserfromhell as mw
        runtime=(root/cfg['parser_runtime']).resolve()
        if not runtime.is_relative_to(root/'data/interim')or not Path(mw.__file__).resolve().is_relative_to(runtime):raise ValueError('unexpected wiki parser runtime')
        for item in cfg['parser_artifacts']:
            artifact=(root/item['path']).resolve()
            if not artifact.is_relative_to(root/'data/interim')or file_hash(artifact)!=item['sha256']:raise ValueError('wiki parser artifact changed')
            bindings[artifact]=item['sha256']
        failures=(staging/'failures.jsonl').open('w',encoding='utf-8')
        for ref in cfg['inputs']:
            path=(root/ref['path']).resolve()
            if not path.is_relative_to(root/'data/quarantine/full-unification'):raise ValueError('unapproved source database path')
            if file_hash(path)!=ref['sha256']:raise ValueError('frozen wiki database changed')
            bindings[path]=ref['sha256'];source=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);source.execute('PRAGMA query_only=ON')
            seen=0
            try:
                for rid,payload in source.execute('SELECT rid,payload FROM records ORDER BY rowid'):
                    parent=final_record(SimpleNamespace(db=source),Store.unpack(payload));seen+=1
                    original=parent['content']['text'];language=parent['metadata']['language']
                    if parent['metadata'].get('content_format')!='wikitext_lossless' or language!=ref['language']:raise ValueError('unexpected wiki input record format')
                    try:
                        result=parse(original)
                        cid=digest([rid,VERSION,result['text_sha256']])
                        state='parsed_with_unresolved_structures' if any(s['issues']for s in result['segments'])else'parsed_plain_prose'
                        row=dict(schema_version='wiki-parsed-candidate-v1',record_id=cid,parent_record_id=rid,
                                 doc_id=parent['doc_id'],parent_doc_version=text_hash(original),
                                 source_id=parent['source_id'],source_hash=parent['source_hash'],
                                 source_family=parent['source_family'],split=parent['split'],split_group_id=parent['split_group_id'],
                                 upstream_locator=parent['upstream_locator'],language=language,title=parent['content']['title'],
                                 source_attribution={k:parent['metadata'].get(k)for k in ['canonical_url','revision_url','revision_id','revision_timestamp','page_id','license_declarations','obligations']},
                                 original_source_ref=ref,source_text=original,parsed=result,state=state,
                                 rights=parent['rights'],original_quality=parent['quality'],human_review_performed=False,
                                 scope='Local parsed candidate inspection; unknown purposes stay quarantined; not approved consultation evidence.')
                        packed=Store.pack(row)
                        if len(json.dumps(row,ensure_ascii=False).encode())>64*1024*1024:raise ValueError('parsed record exceeds bounded inspection size')
                        db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?)',(cid,language,row['title'],len(original),len(result['text']),len(result['templates']),len(result['tables']),state,packed))
                        counts[language+'_parsed']+=1;counts['parsed_records']+=1;counts['source_chars']+=len(original);counts['parsed_chars']+=len(result['text']);counts['templates']+=len(result['templates']);counts['tables']+=len(result['tables']);counts['references']+=len(result['references'])
                        issues.update({issue for s in result['segments']for issue in s['issues']})
                    except (ValueError,RecursionError,TypeError,AttributeError)as exc:
                        failures.write(json.dumps(dict(parent_record_id=rid,language=language,error_type=type(exc).__name__,reason=str(exc),source_text_sha256=text_hash(original)))+'\n');counts['parse_failed']+=1
                    if seen%100==0:
                        db.commit();atomic_json(work/'_status.json',dict(at=now(),status='parsing',language=language,input_seen=seen,counts=dict(counts)));print(language,seen,dict(counts),flush=True)
            finally:source.close()
            if seen!=ref['records']:raise ValueError('frozen wiki parent count mismatch')
        failures.close();db.commit();db.close()
        for path,sha in bindings.items():
            if file_hash(path)!=sha:raise ValueError('wiki parse input or code changed')
        result=dict(schema_version='wiki-structured-parse-release-v1',at=now(),run_id=run_id,status='parsed_quarantined',counts=dict(counts),issue_record_counts=dict(issues),inputs=cfg['inputs'],parser_version=VERSION,source_node_coverage=1.0,
                    database_path=str((target/'records.sqlite').relative_to(root)),database_sha256=file_hash(staging/'records.sqlite'),
                    failures_sha256=file_hash(staging/'failures.jsonl'),config_sha256=bindings[config_path],implementation_sha256={str(p.relative_to(root)):s for p,s in bindings.items()if p.suffix=='.py'},
                    formal_R1=0,index_eligible_chunks=0,train=0,distillation_generated=0,
                    scope='Every frozen selected parent attempted; explicit unsupported structures and failures retained. Local candidate inspection, not permission expansion or a claim of complete MediaWiki rendering.')
        atomic_json(staging/'consumption.json',result);target.parent.mkdir(parents=True,exist_ok=True);staging.rename(target);atomic_json(manifest,result)
        atomic_json(work/'_status.json',dict(at=now(),status='completed',counts=dict(counts)))
        return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--config',type=Path,required=True);ap.add_argument('--run-id',required=True);args=ap.parse_args()
    print(json.dumps(run(args.root,args.config,args.run_id),ensure_ascii=False,indent=2))
