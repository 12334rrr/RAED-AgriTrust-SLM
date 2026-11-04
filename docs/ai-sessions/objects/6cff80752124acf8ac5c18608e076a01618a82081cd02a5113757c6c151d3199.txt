"""Math-risk refinement of the already safety-filtered local reading release."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shutil
import sqlite3

from .auto_release.corpus_context import merge
from .auto_release.index_v2 import build_sharded_index
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, file_hash
from .data_pipeline.store import Store
from .reference_library import Library
from .reference_safety import check as safety_check
from .selection_view import json_rows, unpack
from .source_math import VERSION as MATH_VERSION

VERSION='local-reference-jats-math-scope-v1'
NOTICE='可用于本机阅读、引用和检索实验；已依据原始JATS隔离数字底数上标、数字Unicode上标及富数学风险窗口，并从上下文与索引排除。其他数学语义、事实准确率及风险召回未测。训练、蒸馏、外发、再分发与正式R1–R4未由本版本放行。'


def inventory(root, ref):
    verify_binding(root, ref); m=json.loads((root/ref['path']).read_text())
    if m.get('schema_version') != MATH_VERSION: raise ValueError('unsupported math inventory')
    for r in m['inputs']+m['outputs']: verify_binding(root, r)
    path=(root/ref['path']).parent
    return m,{r['chunk_id']:r for r in json_rows(path/'flagged.jsonl')}


def retained_row(row):
    status='outside_flagged_original_JATS_nodes' if row.get('upstream_locator',{}).get('type')=='jats_xml' else 'not_jats_not_mathematically_certified'
    access=dict(row['local_reference'], math_scope=dict(version=VERSION, status=status,
         mathematical_semantic_accuracy='not_measured', repair_performed=False))
    return dict(row, local_reference=access)


def build(root, run_id, math_manifest):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id): raise ValueError('invalid reference math run')
    source_ref=json.loads((root/'data/manifests/active-reference-library.json').read_text())['manifest']
    source_path=root/source_ref['path']; source=json.loads(source_path.read_text())
    if source.get('math_extension'): raise ValueError('reference math refinement already applied')
    safety_check(root,source_path)
    math_ref=binding(root,Path(math_manifest).resolve()); im,flags=inventory(root,math_ref)
    old=Library(root,source_ref)
    out=root/'data/processed/reference-library'/run_id; out.mkdir(parents=True,exist_ok=False)
    db=sqlite3.connect(out/'library.sqlite')
    db.executescript('CREATE TABLE rows(ordinal INTEGER PRIMARY KEY,cid TEXT UNIQUE,pkey TEXT,language TEXT,title TEXT,payload BLOB);CREATE INDEX parent ON rows(pkey);CREATE INDEX lang ON rows(language,ordinal);CREATE TABLE contexts(pkey TEXT PRIMARY KEY,payload BLOB);')
    decisions={r['chunk_id']:r for r in json_rows(source_path.parent/'accepted-ids.jsonl')}
    grouped=defaultdict(list); counts=Counter(); reasons=Counter(); blocked=[]
    try:
        if im['source_snapshot']!=old.report['source_snapshot']: raise ValueError('math/reference source snapshot differs')
        with (out/'records.jsonl').open('x',encoding='utf-8') as corpus,(out/'accepted-ids.jsonl').open('x',encoding='utf-8') as ids,(out/'math-excluded.jsonl').open('x',encoding='utf-8') as excluded:
            for row in json_rows(source_path.parent/'records.jsonl'):
                cid=row['chunk_id']; counts['incoming']+=1
                if cid in flags:
                    f=flags[cid]
                    if f['source_hash']!=row['source_hash'] or f['doc_version']!=row['doc_version'] or f['parent_span']!=[row['char_start'],row['char_end']]: raise ValueError('reference math flag identity differs')
                    blocked.append(cid); reasons.update({r for item in f['findings'] for r in item['reasons']})
                    excluded.write(json.dumps(f,ensure_ascii=False,sort_keys=True)+'\n'); continue
                pkey=old.db.execute('SELECT pkey FROM rows WHERE cid=?',(cid,)).fetchone()[0]
                row=retained_row(row); proof=dict(decisions[cid],prior_reference_row_sha256=decisions[cid]['row_sha256'],row_sha256=digest(row))
                corpus.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n'); ids.write(json.dumps(proof,ensure_ascii=False,sort_keys=True)+'\n')
                counts['kept']+=1; counts['language:'+row['language']]+=1; grouped[pkey].append(row)
                db.execute('INSERT INTO rows VALUES(?,?,?,?,?,?)',(counts['kept'],cid,pkey,row['language'],row['source_attribution']['title'],Store.pack(row)))
        if not counts['kept']: raise ValueError('refusing empty math reference release')
        for pkey,rows in grouped.items():
            segments,cids=merge(rows); parent=unpack(old.db.execute('SELECT payload FROM contexts WHERE pkey=?',(pkey,)).fetchone()[0])
            db.execute('INSERT INTO contexts VALUES(?,?)',(pkey,Store.pack(dict(segments=segments,chunk_ids=cids,parent_chars=parent['parent_chars'],scope='Only remaining released spans; math and other excluded intervals remain gaps.'))))
        db.commit(); shutil.copyfile(source_path.parent/'excluded.jsonl',out/'excluded.jsonl')
        build_sharded_index(out/'records.jsonl',out/'index',corpus_sha256=file_hash(out/'records.jsonl'),n_shards=4)
        report=dict(old.report,run_id=run_id,records=counts['kept'],documents=len(grouped),by_language={k.removeprefix('language:'):v for k,v in counts.items() if k.startswith('language:')},
                    input_reference_records=counts['incoming'],excluded=len(blocked),exclusion_reasons=dict(reasons),
                    prior_safety_excluded=old.report['excluded'],math_quarantined=len(blocked),notice=NOTICE,mathematical_semantic_accuracy='not_measured')
        dump(out/'report.json',report)
        import inspect
        refs=source['inputs']+source['outputs']+im['inputs']+im['outputs']+[source_ref,math_ref,binding(root,Path(__file__)),binding(root,Path(inspect.getfile(safety_check)))]
        refs=list({r['path']:r for r in refs}.values())
        for ref in refs: verify_binding(root,ref)
        dump(out/'manifest.json',dict(schema_version='local-reference-library-v1',run_id=run_id,inputs=refs,
            outputs=[binding(root,p) for p in sorted(out.rglob('*')) if p.is_file()],config=source['config'],report=binding(root,out/'report.json'),
            accepted_purpose=source['accepted_purpose'],formal_R1_granted=False,safety_extension=source['safety_extension'],
            math_extension=dict(version=VERSION,source_release=source_ref,inventory=math_ref,quarantined_ids=blocked)))
        return out/'manifest.json'
    finally: old.close(); db.close()


def check(root, manifest):
    root=Path(root).resolve(); path=Path(manifest).resolve(); m=json.loads(path.read_text()); extension=m.get('math_extension',{})
    if extension.get('version')!=VERSION: raise ValueError('missing reference math scope')
    safety_check(root,path); source_ref=extension['source_release']; verify_binding(root,source_ref)
    source_path=root/source_ref['path']; safety_check(root,source_path)
    im,flags=inventory(root,extension['inventory']); old=Library(root,source_ref); lib=Library(root,binding(root,path))
    try:
        expected=[]; blocked=[]; grouped=defaultdict(list)
        for row in json_rows(source_path.parent/'records.jsonl'):
            cid=row['chunk_id']
            if cid in flags: blocked.append(cid); continue
            expected.append(cid); wanted=retained_row(row); detail=lib.detail(cid,lib.view)
            if detail['record']!=wanted: raise ValueError('math reference retained row mismatch')
            pkey=old.db.execute('SELECT pkey FROM rows WHERE cid=?',(cid,)).fetchone()[0]; grouped[pkey].append(wanted)
        if blocked!=extension['quarantined_ids'] or list(json_rows(path.parent/'math-excluded.jsonl'))!=[flags[cid] for cid in blocked]: raise ValueError('math reference exclusions mismatch')
        got=[cid for cid, in lib.db.execute('SELECT cid FROM rows ORDER BY ordinal')]
        if got!=expected or set(got)&set(flags): raise ValueError('math reference membership mismatch')
        for pkey,rows in grouped.items():
            segments,cids=merge(rows); actual=unpack(lib.db.execute('SELECT payload FROM contexts WHERE pkey=?',(pkey,)).fetchone()[0])
            old_context=unpack(old.db.execute('SELECT payload FROM contexts WHERE pkey=?',(pkey,)).fetchone()[0])
            if actual['segments']!=segments or actual['chunk_ids']!=cids or actual['parent_chars']!=old_context['parent_chars']: raise ValueError('math reference context exposes excluded intervals')
        if lib.db.execute('SELECT count(*) FROM contexts').fetchone()[0]!=len(grouped): raise ValueError('extra math reference context')
        if (lib.report['records']!=len(expected) or lib.report['documents']!=len(grouped) or lib.report['math_quarantined']!=len(blocked)
                or lib.report['source_snapshot']!=im['source_snapshot']): raise ValueError('math reference count/source mismatch')
        return dict(status='passed',records=len(expected),documents=len(grouped),math_quarantined=len(blocked),formal_R1=0)
    finally: old.close(); lib.close()
