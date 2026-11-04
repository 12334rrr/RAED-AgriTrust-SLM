"""Recover exact-version open-license paragraphs without altering old producers.

An extension of the actual retained 06 release; targets come from its frozen
rights-failure decisions. Every new source is replayed, every old row retained.
"""
from collections import Counter
import inspect,json,re,sqlite3
from pathlib import Path

from . import paragraph_cpt as base
from . import paragraph_cpt_refinement as refinement
from . import source_math
from . import open_license_training as training
from .acquisition import lease
from .auto_release.index_v2 import ShardedBM25Index
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import digest,normalize,text_hash,row_hash
from .data_pipeline.store import Store
from .reference_library import rights_check
from .selection_view import unpack,json_rows

VERSION='paragraph-open-license-recovery-v1'


def source_check(root,cfg):
    """Reuse the recorded successful full audit only with unchanged closure."""
    ref=cfg['source_manifest'];verify_binding(root,ref);m=json.loads((root/ref['path']).read_text())
    if m.get('schema_version')!=base.VERSION or m.get('refinement',{}).get('schema_version')!=refinement.VERSION or m.get('formal_R1_granted')is not False:
        raise ValueError('only the retained source paragraph contract can be extended')
    for module in (base,refinement):
        if binding(root,Path(module.__file__))not in m['inputs']:raise ValueError('audited retained source producer changed')
    evidence_ref=cfg['source_delivery_evidence'];verify_binding(root,evidence_ref);e=json.loads((root/evidence_ref['path']).read_text())
    if e['release']!=ref or e['activation']['active_manifest']!=ref:raise ValueError('source audit release mismatch')
    log=e['activation']['verification'];verify_binding(root,log)
    result=json.loads((root/log['path']).read_text().splitlines()[0])
    if result!=e['verification_raw'] or result.get('status')!='ready' or result.get('formal_R1_R4_completion')is not False or result.get('human_review_performed')is not False:
        raise ValueError('actual successful source audit missing')
    for r in m['inputs']+m['outputs']:verify_binding(root,r)
    refs=m['inputs']+m['outputs']+[ref,evidence_ref,log]
    path=(root/ref['path']).parent
    db=sqlite3.connect((path/'corpus.sqlite').as_uri()+'?mode=ro',uri=True)
    try:
        n=db.execute('SELECT count(*)FROM rows').fetchone()[0];docs=db.execute('SELECT count(DISTINCT pkey)FROM rows').fetchone()[0]
        if (result['knowledge'],result['cpt_train'],result['actual_index_members'],result['documents'])!=(n,n,n,docs) or e['activation']['verified_knowledge']!=n:raise ValueError('audited actual source population differs')
    finally:db.close()
    return m,refs,result


class Inputs(base.Inputs):
    def __init__(self,root,cfg):
        self.extension=cfg;terms=training.check(root,cfg['training_terms']);basecfg=json.loads((root/cfg['base_config']['path']).read_text())
        # The original base initializes its unchanged CC4 proof. The extension
        # independently verifies exact new terms before admitting another label.
        super().__init__(root,basecfg);self.new_terms=terms
        for ref in (cfg['training_terms'],cfg['base_config'],cfg['scope_config'],cfg['source_manifest'],cfg['math_inventory']):self.add(ref)
        for ref in terms['pages']:self.add(ref)
        self.scope=json.loads((root/cfg['scope_config']['path']).read_text())
        if self.scope.get('schema_version')!=refinement.VERSION:raise ValueError('unknown recovered paragraph scope')
        sm=json.loads((root/cfg['math_inventory']['path']).read_text())
        if sm.get('schema_version')!=source_math.VERSION or sm['selection_sha256']!=self.view.m['selection_sha256']:raise ValueError('recovery math scope not bound to selected source')
        self.source=(root/cfg['source_manifest']['path']).parent
        self.source_db=sqlite3.connect((self.source/'corpus.sqlite').as_uri()+'?mode=ro',uri=True)

    def parent_keys(self):
        for pkey,cohort,payload in self.source_db.execute('SELECT pkey,cohort,payload FROM decisions ORDER BY cohort,pkey'):
            old=unpack(payload)
            if 'source_or_rights_replay_failed'not in old.get('reasons',[]):continue
            if self.source_db.execute('SELECT 1 FROM rows WHERE pkey=?',(pkey,)).fetchone():raise ValueError('recovery target already had accepted rows')
            cid=self.view.db.execute('SELECT min(cid) FROM selected WHERE pkey=? AND cohort=?',(pkey,cohort)).fetchone()[0]
            if cid is None:raise ValueError('recovery target no longer in frozen selection')
            yield cohort,pkey,cid

    def materialize(self,name,pkey,cid):
        selected=self.view.get(cid);label=selected['license']
        if label not in self.new_terms['licenses']:raise ValueError('exact source license not covered by new training terms')
        sources,_=self.cohort(name)
        if rights_check(sources[selected['source_id']],self.extension['as_of']):raise ValueError('source index rights no longer valid for recovery date')
        self.cfg=dict(self.cfg,allowed_license=label)
        rows,decision,right=super().materialize(name,pkey,cid)
        if right is None:return rows,decision,right
        right=dict(right);right.pop('decision_id');right.update(training_terms=self.extension['training_terms'],
            local_training_grant=self.new_terms['licenses'][label],license_recovery_version=VERSION)
        right['decision_id']=digest(right)
        md=selected['context_metadata_provenance'];pref=md['parent_reference']
        parent=unpack(self.parents[pref['path']].execute('SELECT payload FROM records WHERE rid=?',(selected['record_id'],)).fetchone()[0])
        math,raw_ref=source_math.parent_findings(self.root,parent);self.add(raw_ref)
        decisions={p.get('chunk_id'):p for p in decision.get('paragraphs',[])};kept=[]
        for row in rows:
            hits=source_math.overlap_findings(row,math)
            reasons=set(refinement.findings(row['text'],self.scope,row['source_attribution']['title']))
            reasons.update(reason for f in hits for reason in f['reasons'])
            if reasons:
                decisions[row['chunk_id']].update(status='quarantine',reasons=sorted(reasons))
                continue
            row=dict(row,rights_decision_id=right['decision_id'],quality=dict(row['quality'],license_recovery_version=VERSION))
            kept.append(row)
        decision['license_recovery']=dict(version=VERSION,license=label,training_terms=self.extension['training_terms'],original_math_risk_nodes=math)
        return kept,decision,right

    def close(self):
        if hasattr(self,'source_db'):self.source_db.close()
        super().close()


def seen_function(db):
    def seen(h,cid):
        old=db.execute('SELECT cid FROM seen WHERE hash=?',(h,)).fetchone()
        if old:return old[0]
        db.execute('INSERT INTO seen VALUES(?,?)',(h,cid));return None
    return seen


def report_for(db,old,run_id):
    report=dict(old);n=db.execute('SELECT count(*) FROM rows').fetchone()[0];reasons=Counter();by_license=Counter();new_math=Counter();new_math_sources=0
    for payload, in db.execute('SELECT payload FROM recovery'):
        d=unpack(payload);reasons.update(d.get('reasons',[]))
        for p in d.get('paragraphs',[]):reasons.update(p['reasons'])
        if 'license_recovery' in d:
            new_math_sources+=1
            for f in d['license_recovery']['original_math_risk_nodes']:new_math.update(f['reasons'])
    for payload, in db.execute('SELECT payload FROM rows'):by_license[unpack(payload)['license']]+=1
    inventory=0;unresolved=0;all_reasons=Counter()
    for payload, in db.execute('SELECT payload FROM decisions'):
        d=unpack(payload);inventory+=d.get('paragraph_count')or 0;unresolved+=d.get('paragraph_count')is None;all_reasons.update(d.get('reasons',[]))
        for p in d.get('paragraphs',[]):all_reasons.update(p['reasons'])
    report.update(knowledge=n,cpt_train=n,documents=db.execute('SELECT count(DISTINCT pkey) FROM rows').fetchone()[0],source_entries=db.execute('SELECT count(*) FROM rights').fetchone()[0],
        original_paragraphs_considered=inventory,parents_with_unresolved_paragraph_inventory=unresolved,by_license=dict(by_license),reasons=dict(all_reasons),
        markup_scope=dict(version=source_math.VERSION,retained_source_scope=old.get('markup_scope'),additional_sources_replayed=new_math_sources,additional_risk_nodes_by_reason=dict(new_math),
            scope='Original JATS nodes replayed; primary title risk applies to all paragraphs, other nodes to overlapping paragraphs. Not measured mathematical semantics or recall.'),
        license_recovery=dict(version=VERSION,run_id=run_id,retained_source_paragraphs=old['knowledge'],additional_paragraphs=n-old['knowledge'],
            source_targets_processed=db.execute('SELECT count(*) FROM recovery').fetchone()[0],reasons=dict(reasons)),
        notice='完整农业研究段落，可用于本机正文训练、阅读和检索；新增源逐篇核对准确开放许可及训练依据，保留署名和修改说明。不是教师蒸馏、专家事实认证或R1–R4验收。')
    return report


def build(root,config,run_id):
    root=Path(root).resolve();config=Path(config).resolve();cfg=json.loads(config.read_text())
    if cfg.get('schema_version')!=VERSION or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid recovery configuration/run')
    with lease(root/'data/interim'/run_id/'_worker.lock'):
        out=root/'data/processed/paragraph-cpt'/run_id
        if (out/'manifest.json').exists():raise ValueError('immutable recovery release exists')
        sm,refs,result=source_check(root,cfg);out.mkdir(parents=True,exist_ok=True)
        path=out/'corpus.sqlite';identity=digest([cfg,binding(root,Path(__file__)),binding(root,config)])
        if not path.exists():
            src=sqlite3.connect(((root/cfg['source_manifest']['path']).parent/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);db=sqlite3.connect(path);src.backup(db);src.close()
            db.execute('CREATE TABLE recovery(pkey TEXT PRIMARY KEY,payload BLOB)');db.execute('DELETE FROM seen')
            for cid,payload in db.execute('SELECT cid,payload FROM rows ORDER BY ordinal'):
                row=unpack(payload);db.execute('INSERT INTO seen VALUES(?,?)',(text_hash(normalize(row['text'])),cid))
            db.execute('INSERT INTO meta VALUES(?,?)',('license_recovery_identity',identity));db.commit()
        else:db=base.open_state(path)
        inputs=None
        try:
            if db.execute('SELECT value FROM meta WHERE key=?',('license_recovery_identity',)).fetchone()!=(identity,):raise ValueError('recovery resume code/config changed')
            for ref, in db.execute('SELECT payload FROM bindings'):verify_binding(root,json.loads(ref))
            inputs=Inputs(root,cfg)
            for r in refs+[binding(root,config),binding(root,Path(__file__)),binding(root,Path(training.__file__)),binding(root,Path(source_math.__file__))]:inputs.add(r)
            for i,(name,pkey,cid) in enumerate(inputs.parent_keys(),1):
                if db.execute('SELECT 1 FROM recovery WHERE pkey=?',(pkey,)).fetchone():continue
                try:rows,decision,right=inputs.materialize(name,pkey,cid)
                except (ValueError,KeyError,OSError)as e:rows=[];right=None;decision=dict(pkey=pkey,cohort=name,status='quarantine',reasons=['source_or_rights_replay_failed'],detail=str(e),paragraph_count=None)
                rows=base.deduplicate(rows,decision,seen_function(db))
                for row in rows:db.execute('INSERT INTO rows(cid,pkey,source_key,payload)VALUES(?,?,?,?)',(row['chunk_id'],pkey,row['source_key'],Store.pack(row)))
                db.execute('UPDATE decisions SET payload=? WHERE pkey=?',(Store.pack(decision),pkey));db.execute('INSERT INTO recovery VALUES(?,?)',(pkey,Store.pack(decision)))
                if right:db.execute('INSERT INTO rights VALUES(?,?)',(right['source_key'],Store.pack(right)))
                for r in inputs.pending:db.execute('INSERT OR IGNORE INTO bindings VALUES(?,?)',(r['path'],json.dumps(r,sort_keys=True)))
                inputs.pending.clear();db.commit()
                if i%50==0:print('recovered source targets',i,'combined paragraphs',db.execute('SELECT count(*)FROM rows').fetchone()[0],flush=True)
            old=json.loads((inputs.source/'report.json').read_text());report=report_for(db,old,run_id)
            if report['license_recovery']['additional_paragraphs']<=0:raise ValueError('recovery produced no new actual training rows')
            base.export_files(root,out,db,inputs.cfg)
            with (out/'recovery-decisions.jsonl').open('x')as f:
                for payload, in db.execute('SELECT payload FROM recovery ORDER BY pkey'):f.write(json.dumps(unpack(payload),ensure_ascii=False,sort_keys=True)+'\n')
            dump(out/'report.json',report);dump(out/'source-verification.json',dict(source_manifest=cfg['source_manifest'],verification=result,recorded_evidence=cfg['source_delivery_evidence']))
            allrefs=[json.loads(r)for r, in db.execute('SELECT payload FROM bindings')]
            for r in allrefs:verify_binding(root,r)
            db.close();db=None
            dump(out/'manifest.json',dict(schema_version=base.VERSION,run_id=run_id,inputs=allrefs,config=binding(root,config),report=binding(root,out/'report.json'),
                 outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],accepted_purposes=['local_train','index'],formal_R1_granted=False,
                 license_recovery=dict(version=VERSION,source_manifest=cfg['source_manifest'])))
            return out/'manifest.json'
        finally:
            if db is not None:db.close()
            if inputs is not None:inputs.close()


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();out=path.parent;m=json.loads(path.read_text())
    if m.get('schema_version')!=base.VERSION or m.get('license_recovery',{}).get('version')!=VERSION or m.get('formal_R1_granted')is not False:raise ValueError('unknown license recovery release')
    for r in m['inputs']+m['outputs']:verify_binding(root,r)
    if {r['path']for r in m['outputs']}!={str(p.relative_to(root))for p in out.rglob('*')if p.is_file()and p!=path}:raise ValueError('unbound recovery output')
    cfg=json.loads((root/m['config']['path']).read_text());sm,refs,result=source_check(root,cfg)
    if cfg['source_manifest']!=m['license_recovery']['source_manifest'] or m['config']not in m['inputs']:raise ValueError('recovery source/config mismatch')
    if any(r not in m['inputs']for r in refs):raise ValueError('unbound retained-source audit closure')
    inputs=Inputs(root,cfg);db=sqlite3.connect((out/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);seen={};expected_count=0;targets=0
    def duplicate(h,cid):
        old=seen.get(h)
        if old is None:seen[h]=cid
        return old
    try:
        old_report=json.loads((inputs.source/'report.json').read_text());old_ids=set();target_keys=set();right_keys=set()
        for pkey,payload in inputs.source_db.execute('SELECT pkey,payload FROM rows ORDER BY ordinal'):
            row=unpack(payload);cid=row['chunk_id'];old_ids.add(cid)
            if duplicate(text_hash(normalize(row['text'])),cid)is not None:raise ValueError('retained source exact duplicate')
            got=db.execute('SELECT pkey,payload FROM rows WHERE cid=?',(cid,)).fetchone()
            if got is None or got[0]!=pkey or unpack(got[1])!=row:raise ValueError('original retained paragraph changed')
            expected_count+=1
        for key,payload in inputs.source_db.execute('SELECT source_key,payload FROM rights'):
            right_keys.add(key)
            got=db.execute('SELECT payload FROM rights WHERE source_key=?',(key,)).fetchone()
            if got is None or unpack(got[0])!=unpack(payload):raise ValueError('original retained rights changed')
        for name,pkey,cid in inputs.parent_keys():
            target_keys.add(pkey)
            try:rows,decision,right=inputs.materialize(name,pkey,cid)
            except(ValueError,KeyError,OSError)as e:rows=[];right=None;decision=dict(pkey=pkey,cohort=name,status='quarantine',reasons=['source_or_rights_replay_failed'],detail=str(e),paragraph_count=None)
            rows=base.deduplicate(rows,decision,duplicate)
            for table in ('decisions','recovery'):
                got=db.execute(f'SELECT payload FROM {table} WHERE pkey=?',(pkey,)).fetchone()
                if got is None or unpack(got[0])!=decision:raise ValueError('recovered original eligibility differs')
            got=[unpack(p)for p, in db.execute('SELECT payload FROM rows WHERE pkey=? ORDER BY ordinal',(pkey,))]
            if got!=rows:raise ValueError('recovered paragraph differs from original source/rights/math replay')
            if right:
                right_keys.add(right['source_key'])
                actual=db.execute('SELECT payload FROM rights WHERE source_key=?',(right['source_key'],)).fetchone()
                if actual is None or unpack(actual[0])!=right:raise ValueError('new local train license proof differs')
            expected_count+=len(rows);targets+=1
        for pkey,payload in inputs.source_db.execute('SELECT pkey,payload FROM decisions'):
            if pkey not in target_keys and db.execute('SELECT payload FROM decisions WHERE pkey=?',(pkey,)).fetchone()[0]!=payload:raise ValueError('untargeted source eligibility changed')
        if db.execute('SELECT count(*)FROM recovery').fetchone()[0]!=targets or db.execute('SELECT count(*)FROM rows').fetchone()[0]!=expected_count or db.execute('SELECT count(*)FROM decisions').fetchone()[0]!=inputs.source_db.execute('SELECT count(*)FROM decisions').fetchone()[0]:raise ValueError('recovery extra/missing members')
        if {key for key, in db.execute('SELECT source_key FROM rights')}!=right_keys:raise ValueError('extra recovered source grants')
        records=json_rows(out/'records.jsonl');train=json_rows(out/'cpt-train.jsonl');ids=set()
        for payload, in db.execute('SELECT payload FROM rows ORDER BY ordinal'):
            row=unpack(payload);cid=row['chunk_id'];sample=next(train,None)
            if next(records,None)!=row or sample is None or sample['row_sha256']!=row_hash(sample) or sample['text']!=row['text'] or sample['sample_id']!=cid or sample['source_attribution']!=row['source_attribution'] or sample['rights_decision_id']!=row['rights_decision_id'] or sample['split']!='train' or sample['teacher_distillation']is not False or sample['human_review_performed']is not False:raise ValueError('actual recovered training export differs')
            ids.add(cid)
        if next(records,None)is not None or next(train,None)is not None:raise ValueError('extra recovered export')
        idx=ShardedBM25Index(out/'index')
        try:indexed=[cid for con in idx._connections()for cid, in con.execute('SELECT chunk_id FROM docs')]
        finally:idx.close()
        report=json.loads((out/'report.json').read_text())
        if report!=report_for(db,old_report,m['run_id']) or set(indexed)!=ids or len(indexed)!=expected_count:raise ValueError('combined actual index or report mismatch')
        if any(r not in m['inputs'] for r in inputs.refs.values()):raise ValueError('unbound actual recovery source dependency')
        if list(json_rows(out/'recovery-decisions.jsonl'))!=[unpack(p)for p, in db.execute('SELECT payload FROM recovery ORDER BY pkey')]:raise ValueError('recovery decision export mismatch')
        return dict(status='ready',knowledge=expected_count,cpt_train=expected_count,retained=len(old_ids),additional=expected_count-len(old_ids),source_targets_replayed=targets,documents=report['documents'],actual_index_members=len(indexed),formal_R1_R4_completion=False)
    finally:inputs.close();db.close()
