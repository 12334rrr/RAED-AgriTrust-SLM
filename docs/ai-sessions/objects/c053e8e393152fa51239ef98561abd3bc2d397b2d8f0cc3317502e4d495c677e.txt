"""Full parsed-Wiki paragraph inventory, preserving all current purpose gates."""
import argparse
from collections import Counter
from contextlib import ExitStack, closing
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.data_pipeline.contract import digest,file_hash,normalize,text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.data_pipeline.pipeline import final_record
from raed_agritrust.data_pipeline.store import Store
from raed_agritrust.data_pipeline.wiki_prose_scope import VERSION,paragraphs


def run(root,manifest,work,output):
    root=root.resolve();manifest=manifest.resolve();work=work.resolve();output=output.resolve()
    if not manifest.is_relative_to(root/'data/manifests')or not work.is_relative_to(root/'data/interim')or not output.is_relative_to(root/'docs/research'):raise ValueError('private local evidence paths required')
    if output.exists()or(work/'_paragraphs.jsonl').exists():raise FileExistsError('immutable inventory exists')
    work.mkdir(parents=True,exist_ok=True);m=json.loads(manifest.read_text());dbpath=root/m['database_path']
    bindings={manifest:file_hash(manifest),dbpath:m['database_sha256'],Path(__file__).resolve():file_hash(Path(__file__).resolve())}
    for path in [root/'src/raed_agritrust/data_pipeline/wiki_prose_scope.py',root/'src/raed_agritrust/data_pipeline/pipeline.py']:
        bindings[path]=file_hash(path)
    for ref in m['inputs']:
        p=(root/ref['path']).resolve()
        if not p.is_relative_to(root/'data/quarantine/full-unification'):raise ValueError('unexpected original parent database')
        bindings[p]=ref['sha256']
    for p,sha in bindings.items():
        if file_hash(p)!=sha:raise ValueError('frozen Wiki dependency changed')
    counts=Counter();reasons=Counter();states=Counter();languages=Counter();keys=set();parent_shape_keys=set();parentdbs={}
    dest=work/'_paragraphs.jsonl'
    with ExitStack()as stack:
        db=stack.enter_context(closing(sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True)))
        out=stack.enter_context(dest.open('x',encoding='utf-8'))
        for rid,payload in db.execute('SELECT id,payload FROM records ORDER BY rowid'):
            row=Store.unpack(payload);assert row['record_id']==rid
            ref=row['original_source_ref'];parentpath=(root/ref['path']).resolve()
            if bindings.get(parentpath)!=ref['sha256']:raise ValueError('unknown frozen parent')
            if parentpath not in parentdbs:parentdbs[parentpath]=stack.enter_context(closing(sqlite3.connect(parentpath.as_uri()+'?mode=ro',uri=True)))
            original=parentdbs[parentpath].execute('SELECT payload FROM records WHERE rid=?',(row['parent_record_id'],)).fetchone()
            if original is None:raise ValueError('original Wiki parent absent')
            parent=final_record(SimpleNamespace(db=parentdbs[parentpath]),Store.unpack(original[0]))
            if (parent['content']['text']!=row['source_text']or text_hash(parent['content']['text'])!=row['parent_doc_version']
                    or any(parent[k]!=row[k]for k in ('doc_id','source_id','source_hash','source_family','split','split_group_id'))
                    or parent['rights']!=row['rights']or parent['quality']!=row['original_quality']):raise ValueError('original Wiki provenance or gate mismatch')
            counts['records']+=1;languages[row['language']]+=1;states[row['original_quality']['terminal_state']]+=1
            text=row['parsed']['text'];counts['parsed_chars']+=len(text)
            for item in paragraphs(row):
                counts['paragraphs']+=1;counts['paragraph_chars']+=item['chars'];reasons.update(item['scope_codes'])
                if item['shape_candidate']:
                    counts['shape_candidate_paragraphs']+=1;key=digest(normalize(text[item['start']:item['end']]))
                    keys.add(key)
                    if item['parent_quality_candidate']:
                        counts['shape_and_parent_candidate_paragraphs']+=1;parent_shape_keys.add(key)
                counts['existing_index_permission_true_paragraphs']+=int(item['index_permission_unchanged'])
                out.write(json.dumps(item,ensure_ascii=False,sort_keys=True)+'\n')
            if counts['records']%500==0:
                if shutil.disk_usage(root).free<100*1024**3:raise OSError('100 GiB reserve reached')
                atomic_json(work/'_status.json',dict(at=now(),status='running',counts=dict(counts)));print('Wiki records',counts['records'],flush=True)
    if counts['records']!=m['counts']['parsed_records']or counts['parsed_chars']!=m['counts']['parsed_chars']:raise ValueError('incomplete parsed inventory')
    for p,sha in bindings.items():
        if file_hash(p)!=sha:raise ValueError('Wiki dependency changed during inventory')
    counts['unique_shape_text_keys_not_R1']=len(keys);counts['unique_shape_and_parent_text_keys_not_R1']=len(parent_shape_keys)
    report=dict(schema_version=VERSION,status='complete',at=now(),counts=dict(counts),by_language=dict(languages),original_quality_states=dict(states),scope_reason_counts=dict(reasons),
        all_original_parent_fields_rights_quality_and_node_ranges_reverified=True,all_current_purpose_decisions_preserved=True,
        evidence=dict(path=str(dest.relative_to(root)),sha256=file_hash(dest),bytes=dest.stat().st_size),
        dependencies=[dict(path=str(p.relative_to(root)),sha256=sha)for p,sha in bindings.items()],
        index_eligible_chunks=0,formal_R1=0,train=0,
        scope='Paragraph-shape inventory of every parsed candidate. Inline nodes kept together; removed/unknown nodes, quotes, attribution notices and parent high-risk state retained as signals. Unique paragraph keys are local diagnostics, not knowledge chunks, a source permission grant, factual calibration or R1 qualification.')
    atomic_json(output,report);atomic_json(work/'_status.json',dict(at=now(),status='complete',counts=dict(counts),report=str(output.relative_to(root))));print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.root,a.manifest,a.work,a.output)
