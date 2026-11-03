"""Separate source roles from rights, topic quality and expert qualification."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import re
import sqlite3

from .acquisition import lease
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import digest,file_hash
from .selection_view import View,verify,unpack

VERSION='selected-evidence-role-inventory-v1'
EVIDENCE_CLASSES={'research_abstract','research_fulltext','encyclopedia_background'}
SCOPES={'original_evidence','ordinary_qa','web_discovery','other_review'}


def classify(parent):
    md=parent['metadata'];kind=parent['record_type'];evidence=md.get('evidence_class')
    flag=md.get('benchmark_or_eval_origin')
    if flag is True or md.get('benchmark_group'):
        role,reason='evaluation_origin','evaluation_or_benchmark_material_not_original_knowledge'
    elif flag is not None and type(flag)is not bool:
        role,reason='unclassified','invalid_evaluation_origin_flag'
    elif kind=='qa' and evidence=='unverified_qa':
        role,reason='ordinary_qa','ordinary_qa_requires_independent_original_evidence'
    elif kind=='metadata' or evidence=='bibliographic_metadata':
        role,reason='discovery_metadata','bibliography_not_standalone_knowledge'
    elif evidence=='unreviewed_web_document':
        role,reason='web_discovery','source_document_scope_and_quality_not_resolved'
    elif kind=='document' and evidence in EVIDENCE_CLASSES:
        role,reason='original_evidence','source_role_only_quality_and_applicability_pending'
    else:
        role,reason='unclassified','unrecognized_source_role_requires_review'
    return dict(role=role,record_type=kind,evidence_class=evidence,r1_source_role_candidate=role=='original_evidence',
                reason=reason,formal_R1_eligible=False,
                scope='Source-role upper bound only; no rights, quality, timeliness, entailment, expert or training grant.')


def audit(root,run_id):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid role inventory ID')
    work=root/'data/interim'/run_id;dest=root/'data/processed/evidence-roles'/run_id
    with lease(work/'_worker.lock'):
        dest.mkdir(parents=True,exist_ok=False)
        pointer_path=root/'data/manifests/active-consolidated-index.json';pointer=json.loads(pointer_path.read_text())
        mp=verify(root,dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256']));m=json.loads(mp.read_text())
        ap=verify(root,dict(path=pointer['audit_path'],sha256=pointer['audit_sha256']));prior=json.loads(ap.read_text())
        if prior.get('status')!='passed' or prior['consumption_sha256']!=pointer['consumption_sha256'] or prior['corpus_sha256']!=m['corpus_sha256']:
            raise ValueError('source roles require the current independently verified selection')
        base=root/'data/processed/acquisition-release'/pointer['run_id']
        refs=[binding(root,p) for p in (pointer_path,mp,ap,base/'selection.sqlite',Path(__file__))]
        view=View(root,m,base);handles={};counts=Counter();by_class=Counter();by_role=defaultdict(Counter)
        db=sqlite3.connect(dest/'roles.sqlite')
        db.execute('CREATE TABLE roles(pkey TEXT PRIMARY KEY,role TEXT NOT NULL,r1_candidate INTEGER NOT NULL,record_type TEXT NOT NULL,evidence_class TEXT,parent_sha TEXT NOT NULL,record_id TEXT NOT NULL,decision_sha TEXT NOT NULL)')
        try:
            for pkey,blob,n,token_length in view.db.execute('SELECT m.pkey,m.payload,count(s.cid),sum(s.length) FROM metadata m JOIN selected s ON s.pkey=m.pkey GROUP BY m.pkey'):
                md=unpack(blob);ref=md['parent_reference']
                if ref['path'] not in handles:
                    path=verify(root,ref);refs.append(binding(root,path));handles[ref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                found=handles[ref['path']].execute('SELECT payload FROM records WHERE rid=?',(md['parent_record_id'],)).fetchone()
                if found is None:raise ValueError('selected parent missing')
                parent=unpack(found[0])
                if digest(parent)!=md['parent_payload_sha256'] or len(parent['content']['text'])!=md['parent_chars']:
                    raise ValueError('selected parent payload changed')
                decision=classify(parent)
                db.execute('INSERT INTO roles VALUES(?,?,?,?,?,?,?,?)',(pkey,decision['role'],int(decision['r1_source_role_candidate']),parent['record_type'],parent['metadata'].get('evidence_class'),md['parent_payload_sha256'],parent['record_id'],digest([VERSION,pkey,md['parent_payload_sha256'],decision])))
                counts['parents']+=1;counts['chunks']+=n
                by_class[str(parent['metadata'].get('evidence_class'))]+=n
                by_role[decision['role']].update(parents=1,chunks=n,token_length=token_length)
                if counts['parents']%10000==0:db.commit();print('role parents',counts['parents'],'chunks',counts['chunks'],flush=True)
            db.commit()
            if counts['parents']!=m['parent_contexts'] or counts['chunks']!=m['index_eligible_chunks']:raise ValueError('source role coverage incomplete')
        finally:
            db.close();view.close()
            for handle in handles.values():handle.close()
        for ref in refs:verify_binding(root,ref)
        candidate=by_role['original_evidence']['chunks']
        report=dict(schema_version=VERSION,status='complete',run_id=run_id,active_snapshot=pointer['run_id'],corpus_sha256=m['corpus_sha256'],
                    source_manifest=dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256']),selection_sha256=m['selection_sha256'],
                    counts=dict(counts),by_role={k:dict(v) for k,v in by_role.items()},by_evidence_class=dict(by_class),
                    r1_source_role_candidate_upper_bound=candidate,r1_minimum_gap_before_other_quality_losses=max(0,1000000-candidate),formal_R1=0,
                    limitation='Every current selected parent payload verified. Role candidate is an upper bound, not qualified R1 or authority/factual quality. Engineering index unchanged.')
        dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=VERSION,source_snapshot=pointer['run_id'],corpus_sha256=m['corpus_sha256'],selection_sha256=m['selection_sha256'],inputs=refs,outputs=[binding(root,dest/'roles.sqlite'),binding(root,dest/'report.json')]))
        return report


class RoleView(View):
    """Same posting-gated scorer/context, with a frozen source-role membership."""
    def __init__(self,root,manifest,base,role_manifest_ref,scope='original_evidence'):
        if scope not in SCOPES:raise ValueError('unknown evidence role scope')
        root=Path(root).resolve();rp=verify(root,role_manifest_ref);rm=json.loads(rp.read_text())
        if (rm.get('schema_version')!=VERSION or rm.get('source_snapshot')!=manifest['output_id'] or rm.get('corpus_sha256')!=manifest['corpus_sha256']
                or rm.get('selection_sha256')!=manifest['selection_sha256']):raise ValueError('source roles do not bind this snapshot')
        role_ref=next(r for r in rm['outputs'] if r['path'].endswith('/roles.sqlite'));path=verify(root,role_ref)
        super().__init__(root,manifest,base)
        connection=None
        try:
            original=self.db
            connection=sqlite3.connect(':memory:')
            connection.execute('ATTACH DATABASE ? AS frozen',((self.base/'selection.sqlite').as_uri()+'?mode=ro',))
            connection.execute('ATTACH DATABASE ? AS rolesdb',(path.as_uri()+'?mode=ro',))
            if connection.execute('SELECT count(*) FROM frozen.metadata m LEFT JOIN rolesdb.roles r ON r.pkey=m.pkey WHERE r.pkey IS NULL').fetchone()[0]:raise ValueError('role membership incomplete')
            condition={'original_evidence':'r.r1_candidate=1', 'ordinary_qa':"r.role='ordinary_qa'",'web_discovery':"r.role='web_discovery'",'other_review':"r.role NOT IN ('original_evidence','ordinary_qa','web_discovery')"}[scope]
            connection.execute('CREATE TEMP VIEW selected AS SELECT s.* FROM frozen.selected s JOIN rolesdb.roles r ON r.pkey=s.pkey WHERE '+condition)
            connection.execute('CREATE TEMP VIEW metadata AS SELECT m.* FROM frozen.metadata m WHERE EXISTS(SELECT 1 FROM selected s WHERE s.pkey=m.pkey)')
            connection.execute('PRAGMA query_only=ON');self.db=connection;original.close()
            self.n,self.total_length=connection.execute('SELECT count(*),coalesce(sum(length),0) FROM selected').fetchone();self.role_scope=scope
        except BaseException:
            if connection is not None and connection is not self.db:connection.close()
            self.close();raise

    def search(self,query,top_k=5):
        if self.n==0 and isinstance(query,str) and type(top_k)is int and 1<=top_k<=64:return []
        return super().search(query,top_k)


def active_role_view(root,scope='original_evidence'):
    root=Path(root).resolve();pointer=json.loads((root/'data/manifests/active-consolidated-index.json').read_text());rp=json.loads((root/'data/manifests/active-evidence-roles.json').read_text())
    m=json.loads(verify(root,dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256'])).read_text())
    return RoleView(root,m,root/'data/processed/acquisition-release'/pointer['run_id'],rp['manifest'],scope)
