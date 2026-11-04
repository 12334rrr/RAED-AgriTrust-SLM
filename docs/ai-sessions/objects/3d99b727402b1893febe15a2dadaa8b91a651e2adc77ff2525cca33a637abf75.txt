"""Versioned subtraction of declarations and out-of-scope research topics."""
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
import re
import sqlite3

from . import paragraph_cpt as base
from .data_completion import binding,dump,verify_binding
from .data_pipeline.store import Store
from .selection_view import unpack,json_rows
from .auto_release.index_v2 import ShardedBM25Index
from . import paragraph_markup_scope

VERSION='paragraph-cpt-scope-refinement-v1'


def findings(text,cfg,title=''):
    result={r['reason']for r in cfg['paragraph_exclusions']if re.search(r['pattern'],text,re.I)}
    result.update(r['reason']for r in cfg.get('title_exclusions',[])if re.search(r['pattern'],title,re.I))
    result.update(cfg.get('_markup_hashes',{}).get(base.text_hash(text),[]))
    return sorted(result)


def source_audit(root,source_ref,sm,cfg):
    """Reuse an actual stable full audit, then replay retained parents below.

    The receipt is not a new qualification: every old input/output hash must
    still match, its log must contain the exact result, and its producer must
    be the producer bound by the original release.
    """
    ref=cfg['source_verification'];verify_binding(root,ref);proof=json.loads((root/ref['path']).read_text())
    if proof.get('schema_version')!='paragraph-source-verification-receipt-v1'or proof.get('source_manifest')!=source_ref or proof.get('process_exit_code')!=0:raise ValueError('full source audit does not bind this release')
    refs=[ref,proof['verification_log'],proof['producer']]
    for r in refs:verify_binding(root,r)
    if proof['producer']!=binding(root,Path(base.__file__))or proof['producer']not in sm['inputs']:raise ValueError('source audit producer changed')
    result=json.loads((root/proof['verification_log']['path']).read_text().splitlines()[0])
    if result!=proof['result']or result.get('status')!='ready'or result.get('formal_R1_R4_completion')is not False:raise ValueError('source audit log/result differs')
    for r in sm['inputs']+sm['outputs']:verify_binding(root,r)
    db=sqlite3.connect((root/source_ref['path']).parent.joinpath('corpus.sqlite').as_uri()+'?mode=ro',uri=True)
    try:
        n=db.execute('SELECT count(*)FROM rows').fetchone()[0];parents=db.execute('SELECT count(*)FROM decisions').fetchone()[0]
        if (result['knowledge'],result['cpt_train'],result['actual_index_members'],result['source_parents_replayed'])!=(n,n,n,parents):raise ValueError('source audit actual scope/count differs')
    finally:db.close()
    return result,refs


def decision_after(source,excluded):
    d=json.loads(json.dumps(source))
    for p in d.get('paragraphs',[]):
        if p.get('chunk_id')in excluded:p.update(status='quarantine',reasons=sorted(set(p['reasons']+excluded[p['chunk_id']]['reasons'])))
    return d


def build(root,source_manifest,config,run_id):
    root=Path(root).resolve();source_manifest=Path(source_manifest).resolve();config=Path(config).resolve();cfg=json.loads(config.read_text())
    if cfg.get('schema_version')!=VERSION or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('unknown declaration refinement')
    out=root/'data/processed/paragraph-cpt'/run_id
    if out.exists():raise ValueError('immutable refinement already exists')
    source_ref=binding(root,source_manifest);sm=json.loads(source_manifest.read_text());source=source_manifest.parent
    if sm.get('schema_version')!=base.VERSION or sm.get('refinement'):raise ValueError('a primary paragraph release is required')
    print('checking stable full source audit and all frozen dependencies',flush=True)
    source_result,audit_refs=source_audit(root,source_ref,sm,cfg)
    markup=None
    if cfg.get('markup_scope'):
        if cfg['markup_scope']!=paragraph_markup_scope.VERSION:raise ValueError('unknown original markup scope')
        markup=paragraph_markup_scope.scan(root,source);cfg=dict(cfg,_markup_hashes=markup['hashes'])
    out.mkdir(parents=True,exist_ok=False);src=sqlite3.connect((source/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);db=sqlite3.connect(out/'corpus.sqlite');excluded={};counts=Counter()
    try:
        src.backup(db)
        for cid,pkey,payload in src.execute('SELECT cid,pkey,payload FROM rows ORDER BY ordinal'):
            row=unpack(payload);why=findings(row['text'],cfg,row['source_attribution']['title'])
            if why:
                e=dict(chunk_id=cid,pkey=pkey,text_sha256=row['text_sha256'],reasons=why,status='quarantine',prior_release=source_ref['path'])
                excluded[cid]=e;counts.update(why);db.execute('DELETE FROM rows WHERE cid=?',(cid,))
        for pkey,payload in src.execute('SELECT pkey,payload FROM decisions'):
            old=unpack(payload);new=decision_after(old,excluded)
            if new!=old:db.execute('UPDATE decisions SET payload=? WHERE pkey=?',(Store.pack(new),pkey))
        db.commit();scfg=json.loads((root/sm['config']['path']).read_text());base.export_files(root,out,db,scfg)
        with(out/'refinement-excluded.jsonl').open('x')as f:
            for e in excluded.values():f.write(json.dumps(e,ensure_ascii=False,sort_keys=True)+'\n')
        if markup:
            with(out/'markup-review.jsonl').open('x')as f:
                for e in markup['evidence']:f.write(json.dumps(e,ensure_ascii=False,sort_keys=True)+'\n')
            dump(out/'markup-report.json',markup['report'])
        report=json.loads((source/'report.json').read_text());n=db.execute('SELECT count(*)FROM rows').fetchone()[0]
        if not n:raise ValueError('required training role is empty after refinement')
        report.update(knowledge=n,cpt_train=n,documents=db.execute('SELECT count(DISTINCT pkey)FROM rows').fetchone()[0],refinement=dict(schema_version=VERSION,source_knowledge=source_result['knowledge'],excluded=len(excluded),reasons=dict(counts)))
        report['reasons'].update(dict(counts));dump(out/'report.json',report)
        if markup:report['markup_scope']=markup['report'];dump(out/'report.json',report)
        dump(out/'source-verification.json',dict(source_manifest=source_ref,result=source_result,stable_audit=cfg['source_verification'],method='Previously executed full original source audit reused only with unchanged hashes; retained parents independently replayed by refined verifier'))
        refs=sm['inputs']+sm['outputs']+audit_refs+[source_ref,binding(root,config),binding(root,Path(__file__))]
        if markup:refs.append(binding(root,Path(paragraph_markup_scope.__file__)))
        refs=list({r['path']:r for r in refs}.values())
        for ref in refs:verify_binding(root,ref)
        db.close();db=None
        dump(out/'manifest.json',dict(schema_version=base.VERSION,run_id=run_id,inputs=refs,config=binding(root,config),source_config=sm['config'],outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],report=binding(root,out/'report.json'),accepted_purposes=['local_train','index'],formal_R1_granted=False,refinement=dict(schema_version=VERSION,source_manifest=source_ref)))
        return out/'manifest.json'
    finally:
        src.close()
        if db is not None:db.close()


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();out=path.parent;m=json.loads(path.read_text())
    if m.get('schema_version')!=base.VERSION or m.get('refinement',{}).get('schema_version')!=VERSION or m.get('formal_R1_granted')is not False:raise ValueError('unknown refined paragraph contract')
    for ref in m['inputs']+m['outputs']+[m['config'],m['source_config']]:verify_binding(root,ref)
    if m['config']not in m['inputs']or m['refinement']['source_manifest']not in m['inputs']:raise ValueError('unbound refinement configuration/source')
    if {r['path']for r in m['outputs']}!={str(p.relative_to(root))for p in out.rglob('*')if p.is_file()and p!=path}:raise ValueError('unbound or relocated refined output')
    source=(root/m['refinement']['source_manifest']['path']).parent;cfg=json.loads((root/m['config']['path']).read_text());scfg=json.loads((root/m['source_config']['path']).read_text())
    sm=json.loads((source/'manifest.json').read_text())
    if sm['config']!=m['source_config']:raise ValueError('refinement source configuration differs')
    source_audit(root,m['refinement']['source_manifest'],sm,cfg)
    markup=None
    if cfg.get('markup_scope'):
        if cfg['markup_scope']!=paragraph_markup_scope.VERSION:raise ValueError('unknown original markup scope')
        markup=paragraph_markup_scope.scan(root,source);cfg=dict(cfg,_markup_hashes=markup['hashes'])
        if list(json_rows(out/'markup-review.jsonl'))!=markup['evidence']or json.loads((out/'markup-report.json').read_text())!=markup['report']:raise ValueError('actual original markup scope proof differs')
    src=sqlite3.connect((source/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);db=sqlite3.connect((out/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);inputs=None;excluded={};kept=set();docs=set()
    try:
        records=json_rows(out/'records.jsonl');training=json_rows(out/'cpt-train.jsonl')
        for row,sample in zip_longest(json_rows(source/'records.jsonl'),json_rows(source/'cpt-train.jsonl')):
            if row is None or sample is None or sample['sample_id']!=row['chunk_id']:raise ValueError('primary source export pairing differs')
            cid=row['chunk_id'];pkey=src.execute('SELECT pkey FROM rows WHERE cid=?',(cid,)).fetchone()[0];why=findings(row['text'],cfg,row['source_attribution']['title'])
            if why:excluded[cid]=dict(chunk_id=cid,pkey=pkey,text_sha256=row['text_sha256'],reasons=why,status='quarantine',prior_release=m['refinement']['source_manifest']['path']);continue
            if next(records,None)!=row or next(training,None)!=sample:raise ValueError('refined knowledge or training differs from original subset')
            actual=db.execute('SELECT payload FROM rows WHERE cid=?',(cid,)).fetchone()
            if actual is None or unpack(actual[0])!=row:raise ValueError('refined database and export differ')
            kept.add(cid);docs.add(pkey)
        if next(records,None)is not None or next(training,None)is not None or list(json_rows(out/'refinement-excluded.jsonl'))!=list(excluded.values()):raise ValueError('extra export or wrong exclusion inventory')
        for pkey,payload in src.execute('SELECT pkey,payload FROM decisions'):
            got=db.execute('SELECT payload FROM decisions WHERE pkey=?',(pkey,)).fetchone()
            if got is None or unpack(got[0])!=decision_after(unpack(payload),excluded):raise ValueError('actual revised paragraph eligibility differs')
        inputs=base.Inputs(root,scfg)
        for pkey, in src.execute('SELECT DISTINCT pkey FROM rows ORDER BY pkey'):
            d=unpack(src.execute('SELECT payload FROM decisions WHERE pkey=?',(pkey,)).fetchone()[0]);cid=d['selected_children'][0]['chunk_id']
            rows,decision,right=inputs.materialize(d['cohort'],pkey,cid)
            # Original normalized duplicates remain linked to the primary
            # version; subtraction never resurrects one into training.
            original={cid for cid, in src.execute('SELECT cid FROM rows WHERE pkey=?',(pkey,))}
            wanted=[r for r in rows if r['chunk_id']in original and not findings(r['text'],cfg,r['source_attribution']['title'])]
            actual=[unpack(p)for p, in db.execute('SELECT payload FROM rows WHERE pkey=? ORDER BY ordinal',(pkey,))]
            if wanted!=actual:raise ValueError('remaining paragraphs differ from original JATS/license replay')
            if right:
                got=db.execute('SELECT payload FROM rights WHERE source_key=?',(right['source_key'],)).fetchone()
                if got is None or unpack(got[0])!=right:raise ValueError('remaining train rights differ from primary license')
        idx=ShardedBM25Index(out/'index')
        try:actual=[cid for con in idx._connections()for cid, in con.execute('SELECT chunk_id FROM docs')]
        finally:idx.close()
        report=json.loads((out/'report.json').read_text())
        if not kept or len(actual)!=len(kept)or set(actual)!=kept or db.execute('SELECT count(*)FROM rows').fetchone()[0]!=len(kept):raise ValueError('refined full index membership differs')
        if (report['knowledge'],report['cpt_train'],report['documents'],report['refinement']['excluded'])!=(len(kept),len(kept),len(docs),len(excluded))or report['human_review_performed']is not False or report['formal_R1_R4_completion']is not False or report['teacher_distillation']!=0:raise ValueError('refined report or acceptance claim differs')
        return dict(status='ready',knowledge=len(kept),cpt_train=len(kept),documents=len(docs),actual_index_members=len(actual),declarations_quarantined=len(excluded),accepted_source_parents_replayed=len(docs),scope=VERSION,human_review_performed=False,formal_R1_R4_completion=False)
    finally:
        if inputs is not None:inputs.close()
        src.close();db.close()
