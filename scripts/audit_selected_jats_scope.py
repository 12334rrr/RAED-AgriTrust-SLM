"""Audit nested JATS media in all parents of a frozen selected view."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from raed_agritrust.data_pipeline.contract import digest, file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.data_pipeline.jats import read
from raed_agritrust.data_pipeline.jats_scope import VERSION, excluded_blocks, overlaps
from raed_agritrust.selection_view import View, unpack, verify


def audit(root, run, work, output, coverage_report):
    root=root.resolve();work=work.resolve();output=output.resolve()
    if not __debug__:raise RuntimeError('normal Python required')
    if not work.is_relative_to(root/'data/interim')or not output.is_relative_to(root/'docs/research'):raise ValueError('private evidence paths required')
    if output.exists():raise FileExistsError(output)
    work.mkdir(parents=True,exist_ok=True)
    mp=root/'data/manifests'/run/'consumption.json';mr=dict(path=str(mp.relative_to(root)),sha256=file_hash(mp))
    m=json.loads(mp.read_text());proof=json.loads(coverage_report.read_text())
    if (proof['status']!='complete'or proof['manifest']!=mr
            or proof.get('all_selected_chunks_and_parent_spans_reverified')is not True):raise ValueError('complete frozen span audit required')
    refs=[mr,dict(path=str(coverage_report.relative_to(root)),sha256=file_hash(coverage_report))]
    refs+=list(m['parent_references'].values())
    refs=list({x['path']:x for x in refs}.values())
    code=[dict(path=str(p.relative_to(root)),sha256=file_hash(p))for p in [Path(__file__).resolve(),root/'src/raed_agritrust/data_pipeline/jats_scope.py',root/'src/raed_agritrust/data_pipeline/jats.py']]
    for ref in refs:verify(root,ref)
    counts=Counter();parents={};raw={};view=View(root,m,root/'data/processed/acquisition-release'/run)
    evidence=work/'_structural-exclusions.jsonl';bindings=work/'_jats-source-bindings.json'
    if evidence.exists()or bindings.exists():raise FileExistsError('immutable evidence exists')
    try:
        with evidence.open('x',encoding='utf-8')as out:
            query=view.db.execute('SELECT m.pkey,m.payload,count(*) FROM metadata m JOIN selected s ON s.pkey=m.pkey GROUP BY m.pkey')
            for pkey,payload,n in query:
                md=unpack(payload);pref=md['parent_reference']
                if pref['path']not in parents:
                    p=verify(root,pref);parents[pref['path']]=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
                found=parents[pref['path']].execute('SELECT payload FROM records WHERE rid=?',(md['parent_record_id'],)).fetchone()
                if found is None:raise ValueError('frozen parent absent')
                parent=unpack(found[0]);text=parent['content']['text']
                if digest(parent)!=md['parent_payload_sha256']or len(text)!=md['parent_chars']:raise ValueError('frozen parent mismatch')
                counts['parents']+=1;counts['chunks']+=n
                if parent['upstream_locator'].get('type')=='jats_xml':
                    counts['jats_parents']+=1;counts['jats_chunks']+=n
                    path=root/parent['upstream_locator']['path']
                    if not path.resolve().is_relative_to(root/'data/raw/external/pmc'):raise ValueError('unexpected JATS raw path')
                    sha=file_hash(path)
                    if sha!=parent['source_hash']:raise ValueError('original JATS bytes changed')
                    if str(path)in raw and raw[str(path)]['sha256']!=sha:raise ValueError('inconsistent original source binding')
                    raw[str(path)]=dict(path=str(path.relative_to(root)),sha256=sha)
                    tree=ET.fromstring(read(path)['original_xml'])
                    bad=excluded_blocks(tree,text,parent['metadata']['source_positions'])
                    counts['nested_media_blocks']+=len(bad)
                    if bad:
                        counts['parents_with_nested_media_blocks']+=1
                        for cid,cohort in view.db.execute('SELECT cid,cohort FROM selected WHERE pkey=? ORDER BY ordinal',(pkey,)):
                            row=view.get(cid);a,b=row['char_start'],row['char_end'];hit=overlaps(bad,a,b)
                            if not hit:continue
                            if row['source_hash']!=sha or text[a:b]!=row['text']:raise ValueError('selected source span mismatch')
                            counts['excluded_selected_chunks']+=1
                            out.write(json.dumps(dict(chunk_id=cid,cohort=cohort,parent_key=pkey,record_id=parent['record_id'],
                                source_path=str(path.relative_to(root)),source_hash=sha,char_start=a,char_end=b,blocks=hit,
                                reason='flattened_block_contains_excluded_media'),ensure_ascii=False,sort_keys=True)+'\n')
                if counts['parents']%10000==0:
                    if shutil.disk_usage(root).free<100*1024**3:raise OSError('100 GiB reserve reached')
                    atomic_json(work/'_structural-status.json',dict(status='running',at=now(),counts=dict(counts)))
                    print('scope parents',counts['parents'],'exclusions',counts['excluded_selected_chunks'],flush=True)
        if counts['parents']!=m['parent_contexts']or counts['chunks']!=m['index_eligible_chunks']:raise ValueError('incomplete membership audit')
        atomic_json(bindings,list(raw.values()))
        for ref in refs+code+list(raw.values()):
            if file_hash(root/ref['path'])!=ref['sha256']:raise ValueError('source dependency changed')
        report=dict(schema_version=VERSION,status='complete',at=now(),source_view=mr,source_selection_sha256=m['selection_sha256'],
            source_corpus_sha256=m['corpus_sha256'],counts=dict(counts),all_selected_parents_evaluated=True,
            all_jats_position_nodes_and_original_hashes_verified=True,
            exclusions=dict(path=str(evidence.relative_to(root)),sha256=file_hash(evidence)),
            raw_bindings=dict(path=str(bindings.relative_to(root)),sha256=file_hash(bindings)),
            dependencies=refs,code=code,formal_R1=0,
            scope='All frozen selected parents inspected. Entire p/title block is excluded when it flattens a table/figure/graphic/media/caption/supplementary descendant; no guessed subnode text offsets or source rewrite. Existing explicit block exclusions continue separately. A conservative scope restriction, not new authorization or factual acceptance.')
        atomic_json(output,report);atomic_json(work/'_structural-status.json',dict(status='complete',at=now(),report=str(output.relative_to(root)),counts=dict(counts)))
        print(json.dumps(dict(status='complete',counts=dict(counts))),flush=True)
    finally:
        view.close()
        for db in parents.values():db.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--run-id',required=True);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--coverage-report',type=Path,required=True)
    a=p.parse_args();audit(a.root,a.run_id,a.work,a.output,a.coverage_report.resolve())
