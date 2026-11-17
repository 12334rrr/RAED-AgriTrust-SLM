"""Replay new licensed PMC candidates against parents, math and source-purpose rules."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.auto_release.ledger_v2 import AutoLedger
from raed_agritrust.data_completion import binding,verify_binding,dump,language_disposition
from raed_agritrust.data_pipeline.contract import normalize,text_hash
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.evaluation_reservations import load_active
from raed_agritrust.knowledge_quality import safety_findings
from raed_agritrust.selection_view import unpack
from raed_agritrust.source_math import parent_findings,overlap_findings
from raed_agritrust.title_scope import TitlePolicy


def screen(run_id,output_id):
    manifest=ROOT/'data/manifests'/output_id/'consumption.json'
    release=json.loads(manifest.read_text());base=release['base_run']
    corpus=ROOT/'data/processed/acquisition-release'/output_id/'knowledge_corpus.jsonl'
    if binding(ROOT,corpus)['sha256']!=release['corpus_sha256']:raise ValueError('licensed corpus changed')
    parent_db=ROOT/'data/quarantine/full-unification'/base/'state.sqlite'
    title_path=ROOT/'configs/data-quality/title-scope-v2.json'
    policy=TitlePolicy(json.loads(title_path.read_text()))
    ledger_dir=manifest.parent
    researched=ledger_dir/'sources.researched.json';auto=ledger_dir/'sources.auto-verified.json'
    ledger=AutoLedger(ROOT,[],str(researched.relative_to(ROOT)),str(auto.relative_to(ROOT)))
    reserved,resrefs=load_active(ROOT)
    refs=[binding(ROOT,p)for p in (manifest,corpus,parent_db,title_path,researched,auto,Path(__file__))]+resrefs
    db=sqlite3.connect(parent_db.as_uri()+'?mode=ro',uri=True)
    out=ROOT/'data/processed/pmc-continuation-screen'/run_id;out.mkdir(parents=True,exist_ok=False)
    counts=Counter();reasons=Counter();parents={};permissions={};seen=set()
    as_of=datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    with (out/'candidates.jsonl').open('w') as accepted,(out/'quarantine.jsonl').open('w') as quarantine:
        for line in corpus.open():
            row=json.loads(line);why=[];sid=row['source_id'];rid=row['record_id']
            if rid not in parents:
                found=db.execute('SELECT payload FROM records WHERE rid=?',(rid,)).fetchone()
                if found is None:raise ValueError('missing real parent')
                parent=unpack(found[0]);findings,raw_ref=parent_findings(ROOT,parent)
                refs.append(raw_ref);parents[rid]=(parent,findings,policy.review(parent))
            parent,math,title=parents[rid]
            a,b=row['char_start'],row['char_end']
            if not 0<=a<b<=len(parent['content']['text']) or parent['content']['text'][a:b]!=row['text']:
                raise ValueError('source span differs')
            if text_hash(row['text'])!=row['text_sha256'] or text_hash(parent['content']['text'])!=row['doc_version']:
                raise ValueError('source version differs')
            if sid not in permissions:permissions[sid]=(ledger.effective_record(sid),ledger.decisions([sid]))
            source,permission=permissions[sid]
            if not permission['purposes']['index']['eligible'] or permission['decision_ref']!=row['rights_decision_ref']:
                why.append('index_rights_unresolved')
            if source.get('valid_until','')<as_of or source.get('valid_from',as_of)>as_of:why.append('rights_expired_or_future')
            if row['split']!='train' or row['source_family']in reserved:why.append('heldout_or_nonproduction')
            if title['provisional_default_query_block']:why.append('title_scope_requires_review')
            if overlap_findings(row,math):why.append('source_math_requires_review')
            if safety_findings(row['text']):why.append('safety_requires_review')
            language=language_disposition(row['text'],parent.get('language')or'')
            if language['conflict']or not language['supported']:why.append('language_requires_review')
            key=text_hash(normalize(row['text']))
            if key in seen:why.append('duplicate_text')
            seen.add(key)
            state='quarantine'if why else 'machine_screened_pending_semantics'
            item=dict(record=row,state=state,reasons=why,title_review=title,
                      source_math_checked=True,source_span_verified=True,permission=permission,
                      formal_R1_qualified=False,semantic_review=None)
            (quarantine if why else accepted).write(json.dumps(item,ensure_ascii=False)+'\n')
            counts[state]+=1;reasons.update(why)
    db.close()
    refs=list({r['path']:r for r in refs}.values())
    for ref in refs:verify_binding(ROOT,ref)
    dump(out/'report.json',dict(counts=counts,reasons=reasons,parents=len(parents),formal_R1_qualified=0,
        scope='new-source screening only; current active corpus not switched; semantic and near-duplicate recall unmeasured'))
    dump(out/'manifest.json',dict(version='new-pmc-source-screen-v1',inputs=refs,
                                 outputs=[binding(ROOT,p)for p in sorted(out.iterdir())]))
    print(json.dumps(dict(run_id=run_id,counts=counts,reasons=reasons)),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--acquisition-run',required=True);p.add_argument('--license-run',required=True)
    p.add_argument('--run-id',required=True);a=p.parse_args()
    if any(not re.fullmatch('[a-z0-9-]{3,70}',s)for s in (a.acquisition_run,a.license_run,a.run_id)):p.error('invalid IDs')
    work=ROOT/'data/interim'/a.run_id
    with lease(work/'_worker.lock'):
        wave=1
        while True:
            output=a.acquisition_run+f'-w{wave:03d}-licensed-index'
            path=ROOT/'data/manifests'/output/'consumption.json'
            while not path.exists():
                if live_lease(ROOT/'data/interim'/a.license_run/'_worker.lock')is not True:
                    dump(work/'_status.json',dict(status='license_upstream_not_live',waiting_for=output));return
                dump(work/'_status.json',dict(status='waiting_for_live_license_worker',wave=wave));time.sleep(30)
            run=a.run_id+f'-w{wave:03d}'
            if not(ROOT/'data/processed/pmc-continuation-screen'/run/'manifest.json').exists():screen(run,output)
            dump(work/'_status.json',dict(status='wave_screened',wave=wave))
            wave+=1


if __name__=='__main__':main()
