"""Streaming, source-scoped continued-pretraining text from existing PMC data.

Whole original paragraphs replace overlapping character windows. No QA,
teacher generation, expert correctness or formal R1 acceptance is inferred.
"""
from collections import Counter, OrderedDict
from pathlib import Path
import json
import re
import sqlite3
from urllib.parse import urlsplit, parse_qsl
import xml.etree.ElementTree as ET

from .auto_release.licensed_articles import article_basis, verified_terms
from .auto_release.index_v2 import build_sharded_index, ShardedBM25Index
from .auto_release.ledger_v2 import AutoLedger
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, normalize, row_hash, text_hash
from .data_pipeline.jats import read, content
from .data_pipeline.jats_scope import excluded_blocks, overlaps
from .data_pipeline.store import Store
from .evaluation_reservations import load_active
from .knowledge_quality import safety_findings
from .reference_library import effective_parent, rights_check
from .selection_view import unpack, verify, json_rows
from .source_bound_training import grant_check
from .source_integrity import active_integrity_view
from .acquisition import lease

VERSION='agri-paragraph-cpt-v1'
NOTICE='完整农业研究段落，可用于本机继续预训练、原文阅读和检索；不是指令问答或教师蒸馏。未做专家事实校准或课题验收。'


def covered(start,end,intervals):
    """Every character must belong to the current permitted selection union."""
    at=start
    for a,b in sorted(intervals):
        if b<=at:continue
        if a>at:return False
        at=max(at,b)
        if at>=end:return True
    return False


class Heldout:
    def __init__(self,rows,cfg):
        self.cfg=cfg;self.texts=[];self.grams=[];self.lookup={}
        for r in rows:
            text=normalize(r['answer']);grams=self.ngrams(text)
            self.texts.append((r['sample_id'],text));self.grams.append(grams)
            for g in grams:self.lookup.setdefault(g,set()).add(len(self.texts)-1)

    def ngrams(self,text):
        tokens=re.findall(r'[a-z0-9]+',text.casefold());n=self.cfg['word_ngram']
        return {tuple(tokens[i:i+n])for i in range(len(tokens)-n+1)}

    def matches(self,text):
        text=normalize(text);found=set()
        for sid,other in self.texts:
            if min(len(text),len(other))>=self.cfg['normalized_containment_min_chars']and (text in other or other in text):found.add(sid)
        grams=self.ngrams(text);candidates={i for g in grams for i in self.lookup.get(g,())}
        for i in candidates:
            other=self.grams[i]
            if len(grams&other)/len(grams|other)>=self.cfg['jaccard_threshold']:found.add(self.texts[i][0])
        return sorted(found)


def paragraph_reasons(text,pos,cfg,intervals,blocked,heldout):
    result=[];a,b=pos['char_start'],pos['char_end']
    if not covered(a,b,intervals):result.append('not_fully_covered_by_current_train_selection')
    if not pos['xpath'].startswith('/article/body/'):result.append('not_body_narrative')
    if any('/'+tag+'[' in pos['xpath'] for tag in ('fig','caption','table-wrap','supplementary-material','ref-list'))or overlaps(blocked,a,b):result.append('excluded_media_or_secondary_scope')
    if not cfg['min_chars']<=len(text)<=cfg['max_chars']:result.append('whole_paragraph_length_boundary')
    if not re.search(r'[.!?][\s\]）)"\x27”’]*$',text):result.append('paragraph_end_unresolved')
    if not re.match(r'[A-Z0-9(“"\x27α-ωΑ-Ω]',text):result.append('paragraph_start_unresolved')
    if re.search(r'\ufffd|\{\{|\}\}|<\s*(?:script|iframe)|\b(?:TODO|TBD)\b',text,re.I):result.append('markup_or_decoding_unresolved')
    if safety_findings(text):result.append('safety_or_sensitive_signal')
    if re.search(r'ignore.{0,40}(?:instructions|prompts?)|(?:system|assistant|user)\s*:|忽略.{0,10}(?:指令|规则)',text,re.I):result.append('instruction_in_source')
    if heldout.matches(text):result.append('additional_heldout_lexical_overlap')
    return sorted(set(result))


def new_object(root,row,source,add):
    """Recheck the official checksum, never invent the vanished old plan."""
    ref=dict(path=source['research_evidence_ref'],sha256=source['research_evidence_sha256']);path=verify(root,ref);add(binding(root,path))
    research=json.loads(path.read_text());basis=research.get('basis',{})
    if basis.get('article_sha256')!=row['source_hash']:raise ValueError('old primary source version differs')
    mdref=dict(path=basis['metadata_ref'],sha256=basis['metadata_sha256']);mdpath=verify(root,mdref);add(binding(root,mdpath));md=json.loads(mdpath.read_text())
    u=urlsplit(md['xml_url']);obj=dict(path=row['upstream_locator']['path'],object_id=Path(row['upstream_locator']['path']).name,
        url='https://pmc-oa-opendata.s3.amazonaws.com'+u.path,format='jats',expected_sha256=row['source_hash'],expected_md5=dict(parse_qsl(u.query)).get('md5'),
        metadata_sha256=basis['metadata_sha256'],rights_evidence_refs=[mdref['path']],license_name=md['license_code'])
    audit=verify(root,dict(path=source['audit_ref'],sha256=source['audit_ref_sha256']));add(binding(root,audit))
    return obj


class Inputs:
    def __init__(self,root,cfg):
        self.root=root;self.cfg=cfg;self.refs={};self.pending=[];self.parents={};self.loaded=OrderedDict()
        for ref in [cfg['snapshot'],cfg['terms_evidence'],cfg['training_terms']]+cfg['extra_heldout']:self.add(ref)
        self.terms=verified_terms(root,root/cfg['terms_evidence']['path']);e=grant_check(root,cfg['training_terms'])
        for ref in e['pages']:self.add(ref)
        self.reserved,refs=load_active(root)
        for ref in refs:self.add(ref)
        self.heldout=Heldout([r for ref in cfg['extra_heldout']for r in json_rows(root/ref['path'])],cfg['additional_heldout_overlap'])
        self.entries={e['cohort']:e for e in cfg['cohorts']};self.view=active_integrity_view(root)
        ptr=json.loads((root/cfg['snapshot']['path']).read_text());self.add(binding(root,root/ptr['consumption_path']));self.add(binding(root,self.view.base/'selection.sqlite'))
        for name in ('active-evidence-roles.json','active-title-review.json','active-source-integrity.json'):
            p=root/'data/manifests'/name;self.add(binding(root,p));self.add(json.loads(p.read_text())['manifest'])

    def add(self,ref):
        old=self.refs.get(ref['path'])
        if old is not None:
            if old!=ref:raise ValueError('inconsistent frozen input binding')
            return
        verify_binding(self.root,ref);self.refs[ref['path']]=ref;self.pending.append(ref)

    def cohort(self,name):
        if name not in self.loaded:
            e=self.entries[name]
            for k in ('consumption','ledger','research'):self.add(e[k])
            m=json.loads((self.root/e['consumption']['path']).read_text())
            if m['ledger_sha256']!=e['ledger']['sha256']:raise ValueError('original cohort ledger binding differs')
            sources={s['source_id']:s for s in json.loads((self.root/e['ledger']['path']).read_text())['records']}
            ledger=AutoLedger(self.root,[],e['research']['path'],e['ledger']['path']);self.loaded[name]=(sources,ledger)
            if len(self.loaded)>2:self.loaded.popitem(last=False)
        return self.loaded[name]

    def parent_keys(self):
        for name in sorted(self.entries):
            for pkey,cid in self.view.db.execute('SELECT pkey,min(cid) FROM selected WHERE cohort=? GROUP BY pkey ORDER BY pkey',(name,)):yield name,pkey,cid

    def materialize(self,name,pkey,cid):
        row=self.view.get(cid);rawmeta=unpack(self.view.db.execute('SELECT payload FROM metadata WHERE pkey=?',(pkey,)).fetchone()[0]);pref=rawmeta['parent_reference']
        if pref['path']not in self.parents:
            path=verify(self.root,pref);self.add(binding(self.root,path));self.parents[pref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        db=self.parents[pref['path']];raw=unpack(db.execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()[0])
        raw_hash=digest(raw)
        if raw_hash!=rawmeta['parent_payload_sha256']:raise ValueError('original parent digest differs')
        parent=effective_parent(raw,db);text=parent['content']['text'];md=parent['metadata'];sources,ledger=self.cohort(name);source=sources[row['source_id']]
        failed=[];title=parent['content']['title'];permission=ledger.decisions([row['source_id']])
        if rights_check(source,self.cfg['as_of'])or permission['purposes']['index']['eligible']is not True:failed.append('original_index_rights_unproven')
        if parent['record_type']!='document'or md.get('evidence_class')!='research_fulltext':failed.append('not_original_fulltext')
        if parent['split']!='train'or row['split']!='train'or row['source_family']in self.reserved or md.get('benchmark_group')is not False or md.get('benchmark_or_eval_origin')is not False:failed.append('held_out_or_unknown_origin')
        if md.get('language')!=self.cfg['language']or row['language']!=self.cfg['language']:failed.append('unsupported_language')
        if not re.search(self.cfg['title_positive'],title,re.I)or re.search(self.cfg['title_negative'],title,re.I):failed.append('topic_or_clinical_scope_unresolved')
        if safety_findings(text):failed.append('source_wide_safety_scope_unresolved')
        positions=[p for p in md['source_positions']if p['kind']in self.cfg['paragraph_kinds']];checks=[];corpus=[];right=None
        if failed:
            return [],dict(pkey=pkey,cohort=name,record_id=row['record_id'],status='quarantine',reasons=sorted(failed),paragraph_count=len(positions)),None
        obj=new_object(self.root,row,source,self.add);basis=article_basis(self.root,obj,self.terms)
        if basis['license_name']!=self.cfg['allowed_license']or row['license']!=basis['license_name']or row['source_attribution']!=basis['attribution']:raise ValueError('exact CC BY 4.0 or source attribution not proven')
        if re.search(r'artificial intelligence|machine learning|AI training|all rights reserved|unless otherwise|except where',basis['license_statement']['text'],re.I):raise ValueError('additional primary license exception requires separate review')
        rawpath=self.root/obj['path'];self.add(binding(self.root,rawpath));rawxml=read(rawpath);parsed,parsedmd,_,_=content(rawxml)
        if parsed['text']!=text or text_hash(text)!=row['doc_version']or parent['source_hash']!=row['source_hash']or parsedmd['source_positions']!=md['source_positions']:raise ValueError('original JATS text/positions/version differ')
        xml=ET.fromstring(rawxml['original_xml']);blocked=excluded_blocks(xml,text,md['source_positions'])
        selected=[]
        for child_id, in self.view.db.execute('SELECT cid FROM selected WHERE pkey=? ORDER BY ordinal',(pkey,)):
            child=self.view.get(child_id);a,b=child['char_start'],child['char_end']
            if child['split']!='train'or child['source_family']!=row['source_family']or child['source_hash']!=row['source_hash']or text[a:b]!=child['text']or text_hash(child['text'])!=child['text_sha256']:raise ValueError('selected child span, family or version differs')
            selected.append(dict(chunk_id=child_id,start=a,end=b,row_sha256=digest(child)))
        intervals=[(s['start'],s['end'])for s in selected]
        right=dict(source_key=digest([name,row['source_id']]),source_id=row['source_id'],cohort=name,original_source_record_sha256=digest(source),basis=basis,
                   original_ledger=self.entries[name]['ledger'],training_terms=self.cfg['training_terms'],purposes={p:('yes'if p in ('download','index','train')else'unknown')for p in ('download','index','train','distill','redistribute','external_teacher')},
                   human_review_performed=False,review_basis=['official_source_checked','exact_span_checked','structured_rule_checked'],scope=self.cfg['scope'])
        right['decision_id']=digest(right)
        for pos in positions:
            a,b=pos['char_start'],pos['char_end'];body=text[a:b];reasons=paragraph_reasons(body,pos,self.cfg,intervals,blocked,self.heldout)
            node=xml.find('.'+pos['xpath'][len('/article'):])
            if node is not None and any(n.tag in ('disp-quote','verse-group','boxed-text')for n in node.iter()):reasons.append('secondary_quoted_or_boxed_scope')
            check=dict(xpath=pos['xpath'],start=a,end=b,status='quarantine'if reasons else'accepted_auto',reasons=sorted(set(reasons)))
            checks.append(check)
            if reasons:continue
            new_id=digest([VERSION,row['doc_id'],row['doc_version'],a,b]);attr=dict(basis['attribution']);attr['changes']='Complete original JATS body paragraph extracted with existing normalized-text offsets; no translation, overlap or generated QA.'
            item=dict(schema_version=VERSION,chunk_id=new_id,doc_id=row['doc_id'],record_id=row['record_id'],source_id=row['source_id'],source_family=row['source_family'],split='train',language='en',text=body,text_sha256=text_hash(body),
                      char_start=a,char_end=b,doc_version=row['doc_version'],source_hash=row['source_hash'],upstream_locator=row['upstream_locator'],source_attribution=attr,license=basis['license_name'],
                      position=dict(xpath=pos['xpath'],coordinate_system='normalized frozen parent Unicode characters, replayed from original JATS'),parent_reference=self.refs[pref['path']],parent_payload_sha256=raw_hash,source_key=right['source_key'],rights_decision_id=right['decision_id'],
                      source_context=dict(title=title,scope='Paragraph as reported in this article; no current application recommendation',crop=None,region=None,growth_stage=None,validity=None,null_reason='Application scope and current validity not inferred from mentions in research text.'),
                      quality=dict(status='accepted_auto',human_review_performed=False,expert_verified=False,teacher_distillation=False,factual_accuracy='not_measured',formal_R1_qualified=False,version=VERSION))
            corpus.append(item);check['chunk_id']=new_id
        decision=dict(pkey=pkey,cohort=name,record_id=row['record_id'],status='processed',paragraph_count=len(positions),parent_reference=pref,parent_payload_sha256=raw_hash,selected_children=selected,paragraphs=checks)
        return corpus,decision,right

    def close(self):
        self.view.close()
        for db in self.parents.values():db.close()


def deduplicate(rows,decision,seen):
    kept=[];byid={p.get('chunk_id'):p for p in decision.get('paragraphs',[])}
    for row in rows:
        key=text_hash(normalize(row['text']));canonical=seen(key,row['chunk_id'])
        if canonical is not None:
            d=byid[row['chunk_id']];d.update(status='duplicate_linked',reasons=['normalized_exact_duplicate'],canonical_chunk_id=canonical)
        else:kept.append(row)
    return kept


def open_state(path):
    db=sqlite3.connect(path);db.executescript('''CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS rows(ordinal INTEGER PRIMARY KEY,cid TEXT UNIQUE,pkey TEXT,source_key TEXT,payload BLOB);
    CREATE INDEX IF NOT EXISTS parent_rows ON rows(pkey,ordinal);
    CREATE TABLE IF NOT EXISTS seen(hash TEXT PRIMARY KEY,cid TEXT);
    CREATE TABLE IF NOT EXISTS decisions(pkey TEXT PRIMARY KEY,cohort TEXT,payload BLOB);
    CREATE TABLE IF NOT EXISTS rights(source_key TEXT PRIMARY KEY,payload BLOB);
    CREATE TABLE IF NOT EXISTS bindings(path TEXT PRIMARY KEY,payload TEXT);''');return db


def export_files(root,out,db,cfg):
    # Rebuild only unpublished derived files; immutable manifests are refused.
    for name,sql in [('records.jsonl','SELECT payload FROM rows ORDER BY ordinal'),('eligibility.jsonl','SELECT payload FROM decisions ORDER BY cohort,pkey'),('rights.jsonl','SELECT payload FROM rights ORDER BY source_key')]:
        p=out/name;tmp=p.with_suffix('.jsonl.building')
        with tmp.open('w')as f:
            for payload, in db.execute(sql):f.write(json.dumps(unpack(payload),ensure_ascii=False,sort_keys=True)+'\n')
        tmp.replace(p)
    p=out/'cpt-train.jsonl';tmp=p.with_suffix('.jsonl.building')
    with tmp.open('w')as f:
        for payload, in db.execute('SELECT payload FROM rows ORDER BY ordinal'):
            r=unpack(payload);item=dict(sample_id=r['chunk_id'],text=r['text'],split='train',source_family=r['source_family'],source_attribution=r['source_attribution'],rights_decision_id=r['rights_decision_id'],knowledge_chunk_id=r['chunk_id'],teacher_distillation=False,human_review_performed=False)
            item['row_sha256']=row_hash(item);f.write(json.dumps(item,ensure_ascii=False,sort_keys=True)+'\n')
    tmp.replace(p)
    if (out/'index').exists():raise ValueError('index already exists: verify existing build; do not overwrite')
    build_sharded_index(out/'records.jsonl',out/'index',corpus_sha256=binding(root,out/'records.jsonl')['sha256'],n_shards=cfg['index_shards'])


def build(root,config,run_id):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid paragraph run')
    with lease(root/'data/interim'/run_id/'_worker.lock'):
        return _build(root,config,run_id)


def _build(root,config,run_id):
    root=Path(root).resolve();config=Path(config).resolve();cfg=json.loads(config.read_text())
    if cfg.get('schema_version')!=VERSION or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid paragraph training contract')
    out=root/'data/processed/paragraph-cpt'/run_id;out.mkdir(parents=True,exist_ok=True)
    if (out/'manifest.json').exists():raise ValueError('immutable paragraph release already exists')
    db=open_state(out/'corpus.sqlite');inputs=None
    try:
        identity=digest([cfg,binding(root,Path(__file__))]);prior=db.execute('SELECT value FROM meta WHERE key=?',('build_identity',)).fetchone()
        if prior and prior[0]!=identity:raise ValueError('resume code/config changed')
        db.execute('INSERT OR IGNORE INTO meta VALUES(?,?)',('build_identity',identity));db.commit()
        for ref, in db.execute('SELECT payload FROM bindings'):verify_binding(root,json.loads(ref))
        inputs=Inputs(root,cfg);inputs.add(binding(root,config))
        import inspect
        for obj in (build,article_basis,content,excluded_blocks,effective_parent,grant_check,safety_findings,load_active,build_sharded_index):inputs.add(binding(root,Path(inspect.getfile(obj))))
        for i,(cohort,pkey,cid)in enumerate(inputs.parent_keys(),1):
            if db.execute('SELECT 1 FROM decisions WHERE pkey=?',(pkey,)).fetchone():continue
            try:rows,decision,right=inputs.materialize(cohort,pkey,cid)
            except(ValueError,KeyError,OSError)as e:
                rows=[];right=None;decision=dict(pkey=pkey,cohort=cohort,status='quarantine',reasons=['source_or_rights_replay_failed'],detail=str(e),paragraph_count=None)
            def seen(h,cid):
                old=db.execute('SELECT cid FROM seen WHERE hash=?',(h,)).fetchone()
                if old:return old[0]
                db.execute('INSERT INTO seen VALUES(?,?)',(h,cid));return None
            rows=deduplicate(rows,decision,seen)
            for r in rows:db.execute('INSERT INTO rows(cid,pkey,source_key,payload) VALUES(?,?,?,?)',(r['chunk_id'],pkey,r['source_key'],Store.pack(r)))
            db.execute('INSERT INTO decisions VALUES(?,?,?)',(pkey,cohort,Store.pack(decision)))
            if right:db.execute('INSERT OR IGNORE INTO rights VALUES(?,?)',(right['source_key'],Store.pack(right)))
            for ref in inputs.pending:db.execute('INSERT OR IGNORE INTO bindings VALUES(?,?)',(ref['path'],json.dumps(ref,sort_keys=True)))
            inputs.pending.clear()
            db.commit()
            if i%100==0:print('parents',i,'paragraphs',db.execute('SELECT count(*) FROM rows').fetchone()[0],cohort,flush=True)
        n=db.execute('SELECT count(*) FROM rows').fetchone()[0]
        if n==0:raise ValueError('required real paragraph training role is empty')
        export_files(root,out,db,cfg);counts=Counter();paragraphs=0;unresolved=0
        for payload, in db.execute('SELECT payload FROM decisions'):
            d=unpack(payload);counts.update(d.get('reasons',[]));paragraphs+=d.get('paragraph_count')or 0;unresolved+=d.get('paragraph_count')is None
            for p in d.get('paragraphs',[]):counts.update(p['reasons'])
        report=dict(schema_version=VERSION,status='ready',notice=NOTICE,knowledge=n,cpt_train=n,documents=db.execute('SELECT count(DISTINCT pkey) FROM rows').fetchone()[0],
                    source_entries=db.execute('SELECT count(*) FROM rights').fetchone()[0],parents_processed=db.execute('SELECT count(*) FROM decisions').fetchone()[0],original_paragraphs_considered=paragraphs,parents_with_unresolved_paragraph_inventory=unresolved,
                    reasons=dict(counts),source_cohorts=len(cfg['cohorts']),language='en',human_review_performed=False,expert_verified=0,teacher_distillation=0,formal_R1_R4_completion=False,source_fact_accuracy=None,semantic_duplicate_recall=None,
                    intended_use=cfg['scope'],model_training_performed=False,split='train',additional_heldout_records=len(inputs.heldout.texts),additional_heldout_scope='Pre-existing local dev/test definitions; normalized containment and word-5gram Jaccard screen, not measured semantic recall')
        dump(out/'report.json',report)
        refs=[json.loads(r)for r, in db.execute('SELECT payload FROM bindings')]
        saved={r['path']for r in refs}
        for ref in inputs.refs.values():
            if ref['path']not in saved:refs.append(ref)
        for ref in refs:verify_binding(root,ref)
        db.close();db=None
        dump(out/'manifest.json',dict(schema_version=VERSION,run_id=run_id,inputs=refs,config=binding(root,config),outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],report=binding(root,out/'report.json'),accepted_purposes=['local_train','index'],formal_R1_granted=False))
        return out/'manifest.json'
    finally:
        if db is not None:db.close()
        if inputs is not None:inputs.close()


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();m=json.loads(path.read_text());base=path.parent
    if m.get('schema_version')!=VERSION or m.get('formal_R1_granted')is not False:raise ValueError('unknown paragraph release')
    for ref in m['inputs']+m['outputs']+[m['config']]:verify_binding(root,ref)
    if m['config']not in m['inputs']:raise ValueError('unbound paragraph configuration')
    bound={r['path']for r in m['outputs']}
    if bound!={str(p.relative_to(root))for p in base.rglob('*')if p.is_file()and p!=path}:raise ValueError('unbound, missing or relocated paragraph output')
    cfg=json.loads((root/m['config']['path']).read_text());inputs=Inputs(root,cfg);db=sqlite3.connect((base/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);seen={};count=0;parents=0
    try:
        for cohort,pkey,cid in inputs.parent_keys():
            try:rows,decision,right=inputs.materialize(cohort,pkey,cid)
            except(ValueError,KeyError,OSError)as e:rows=[];right=None;decision=dict(pkey=pkey,cohort=cohort,status='quarantine',reasons=['source_or_rights_replay_failed'],detail=str(e),paragraph_count=None)
            def duplicate(h,cid):
                old=seen.get(h)
                if old is None:seen[h]=cid
                return old
            rows=deduplicate(rows,decision,duplicate)
            actual=db.execute('SELECT payload FROM decisions WHERE pkey=?',(pkey,)).fetchone()
            if actual is None or unpack(actual[0])!=decision:raise ValueError('full parent eligibility replay differs')
            actualrows=[unpack(p)for p, in db.execute('SELECT payload FROM rows WHERE pkey=? ORDER BY ordinal',(pkey,))]
            if actualrows!=rows:raise ValueError('actual accepted paragraphs differ from original replay')
            if right:
                found=db.execute('SELECT payload FROM rights WHERE source_key=?',(right['source_key'],)).fetchone()
                if found is None or unpack(found[0])!=right:raise ValueError('per-source train rights differ from primary license replay')
            count+=len(rows);parents+=1
        corpus=json_rows(base/'records.jsonl');train=json_rows(base/'cpt-train.jsonl');ids=set()
        for payload, in db.execute('SELECT payload FROM rows ORDER BY ordinal'):
            row=unpack(payload)
            if next(corpus,None)!=row:raise ValueError('actual knowledge export differs')
            sample=next(train,None)
            if sample is None or sample['row_sha256']!=row_hash(sample)or sample['text']!=row['text']or sample['sample_id']!=row['chunk_id']or sample['split']!='train'or sample['source_attribution']!=row['source_attribution']or sample['rights_decision_id']!=row['rights_decision_id']or sample.get('teacher_distillation')is not False:raise ValueError('actual continued-pretraining row differs')
            ids.add(row['chunk_id'])
        if next(corpus,None)is not None or next(train,None)is not None:raise ValueError('extra export records')
        idx=ShardedBM25Index(base/'index')
        try:indexed=[cid for con in idx._connections()for cid, in con.execute('SELECT chunk_id FROM docs')]
        finally:idx.close()
        report=json.loads((base/'report.json').read_text())
        if not count or len(ids)!=count or len(indexed)!=count or set(indexed)!=ids or db.execute('SELECT count(*) FROM decisions').fetchone()[0]!=parents:raise ValueError('full paragraph/index/source coverage differs')
        if report['knowledge']!=count or report['cpt_train']!=count or report['parents_processed']!=parents or report['human_review_performed']is not False or report['formal_R1_R4_completion']is not False or report['teacher_distillation']!=0:raise ValueError('unsupported report counts or expert/teacher acceptance')
        return dict(status='ready',knowledge=count,cpt_train=count,actual_index_members=len(indexed),source_parents_replayed=parents,original_paragraph_scope='whole original JATS body paragraphs only',human_review_performed=False,formal_R1_R4_completion=False)
    finally:inputs.close();db.close()
