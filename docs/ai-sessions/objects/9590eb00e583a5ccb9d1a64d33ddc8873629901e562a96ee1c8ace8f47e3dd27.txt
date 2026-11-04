"""Reversible safety scope over an existing, proven local reference release."""
from collections import Counter,defaultdict
import json,re,sqlite3
from pathlib import Path
from .reference_library import Library,verify_release
from .knowledge_quality import safety_findings
from .auto_release.index_v2 import build_sharded_index
from .auto_release.corpus_context import merge
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import digest,file_hash
from .data_pipeline.store import Store
from .selection_view import json_rows

VERSION='local-reference-expanded-safety-v1'


def build(root, run_id):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid safety release run')
    pointer=root/'data/manifests/active-reference-library.json';old=json.loads(pointer.read_text());source_ref=old['manifest'];verify_binding(root,source_ref)
    source_manifest=json.loads((root/source_ref['path']).read_text());source_base=(root/source_ref['path']).parent
    if source_manifest.get('schema_version')!='local-reference-library-v1':raise ValueError('unsupported source reference release')
    for ref in source_manifest['outputs']:verify_binding(root,ref)
    output=root/'data/processed/reference-library'/run_id;output.mkdir(parents=True,exist_ok=False)
    old_db=sqlite3.connect((source_base/'library.sqlite').as_uri()+'?mode=ro',uri=True)
    db=sqlite3.connect(output/'library.sqlite');db.executescript('CREATE TABLE rows(ordinal INTEGER PRIMARY KEY,cid TEXT UNIQUE,pkey TEXT,language TEXT,title TEXT,payload BLOB);CREATE INDEX parent ON rows(pkey);CREATE INDEX lang ON rows(language,ordinal);CREATE TABLE contexts(pkey TEXT PRIMARY KEY,payload BLOB);')
    source_ids={r['chunk_id']:r for r in map(json.loads,(source_base/'accepted-ids.jsonl').read_text().splitlines())}
    grouped=defaultdict(list);counts=Counter();kinds=Counter();parents={};incoming=0;examples=[]
    try:
        with(source_base/'records.jsonl').open()as src,(output/'records.jsonl').open('x')as corpus,(output/'accepted-ids.jsonl').open('x')as ids,(output/'excluded.jsonl').open('x')as rejected:
            for line in src:
                row=json.loads(line);incoming+=1;findings=safety_findings(row['text'])
                if findings:
                    counts['quarantined']+=1;kinds.update(f['kind']for f in findings)
                    rejected.write(json.dumps(dict(chunk_id=row['chunk_id'],findings=findings,reason='expanded_safety_scope_unresolved',previous_reading_status='accepted_auto',formal_R1_qualified=False),ensure_ascii=False)+'\n');examples.append(row['chunk_id']);continue
                pkey=old_db.execute('SELECT pkey FROM rows WHERE cid=?',(row['chunk_id'],)).fetchone()[0]
                if pkey not in parents:parents[pkey]=json.loads(__import__('zlib').decompress(old_db.execute('SELECT payload FROM contexts WHERE pkey=?',(pkey,)).fetchone()[0]))['parent_chars']
                row['local_reference']['expanded_safety_scope']=dict(version=VERSION,status='no_literal_signal_in_this_released_span',scope='This is a literal screen, not measured safety recall or expert correctness. Other source intervals remain excluded.')
                proof=dict(source_ids[row['chunk_id']],prior_reference_row_sha256=source_ids[row['chunk_id']]['row_sha256'],row_sha256=digest(row))
                corpus.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n');ids.write(json.dumps(proof,ensure_ascii=False,sort_keys=True)+'\n')
                counts['kept']+=1;counts['language:'+row['language']]+=1;grouped[pkey].append(row)
                db.execute('INSERT INTO rows VALUES(?,?,?,?,?,?)',(counts['kept'],row['chunk_id'],pkey,row['language'],row['source_attribution']['title'],Store.pack(row)))
        if not counts['kept']:raise ValueError('refusing empty reference release')
        for pkey,rows in grouped.items():
            segments,ids=merge(rows);db.execute('INSERT INTO contexts VALUES(?,?)',(pkey,Store.pack(dict(segments=segments,chunk_ids=ids,parent_chars=parents[pkey],scope='Only remaining released paragraphs; all excluded intervals are gaps.'))))
        db.commit()
        build_sharded_index(output/'records.jsonl',output/'index',corpus_sha256=file_hash(output/'records.jsonl'),n_shards=4)
        report=dict(schema_version='local-reference-library-v1',run_id=run_id,status='ready_for_local_reference',records=counts['kept'],documents=len(grouped),by_language={k.removeprefix('language:'):v for k,v in counts.items()if k.startswith('language:')},input_reference_records=incoming,excluded=counts['quarantined'],exclusion_reasons=dict(kinds),formal_R1=0,human_review_performed=False,source_snapshot=json.loads((source_base/'report.json').read_text())['source_snapshot'],notice='可用于本机原文阅读、引文查找和检索实验；已额外隔离繁体风险词与临床/化学操作字面信号，风险召回及事实准确率未测。训练、蒸馏、外发、再分发及正式R1–R4验收未放行。')
        dump(output/'report.json',report)
        refs=source_manifest['inputs']+source_manifest['outputs']+[source_ref,binding(root,Path(__file__))]
        import inspect
        refs.append(binding(root,Path(inspect.getfile(safety_findings))))
        refs=list({r['path']:r for r in refs}.values())
        for ref in refs:verify_binding(root,ref)
        dump(output/'manifest.json',dict(schema_version='local-reference-library-v1',run_id=run_id,inputs=refs,outputs=[binding(root,p)for p in sorted(output.rglob('*'))if p.is_file()],config=source_manifest['config'],report=binding(root,output/'report.json'),accepted_purpose='local_reference_reading_and_retrieval',formal_R1_granted=False,safety_extension=dict(version=VERSION,source_release=source_ref,quarantined_ids=examples)))
        return output/'manifest.json'
    finally:old_db.close();db.close()


def check(root, manifest):
    root=Path(root).resolve();path=Path(manifest).resolve();m=json.loads(path.read_text());report=verify_release(root,path)
    if m.get('safety_extension',{}).get('version')!=VERSION:raise ValueError('expanded safety proof missing')
    expected=set(m['safety_extension']['quarantined_ids']);exclusions={}
    for r in json_rows(path.parent/'excluded.jsonl'):
        if r['chunk_id']in exclusions:raise ValueError('duplicate safety exclusion')
        exclusions[r['chunk_id']]=r
    if set(exclusions)!=expected:raise ValueError('safety exclusion membership mismatch')
    for row in json_rows(path.parent/'records.jsonl'):
        if safety_findings(row['text']):raise ValueError('literal safety signal leaked back into reference scope')
    db=sqlite3.connect((path.parent/'library.sqlite').as_uri()+'?mode=ro',uri=True)
    try:
        from .selection_view import unpack
        for payload, in db.execute('SELECT payload FROM contexts'):
            for s in unpack(payload)['segments']:
                if safety_findings(s['text']):raise ValueError('excluded literal safety signal leaked through parent context')
    finally:db.close()
    report.update(scope=VERSION,newly_quarantined=len(exclusions),remaining_records=report['records'])
    return report
