"""Prepublication scope refinement of frozen explicit-definition candidates.

Preserve original quote bytes and the retained 55 definitions. Reject finite
clauses, unresolved referents/acronyms and human clinical/mental-health scope.
"""
from collections import Counter
from pathlib import Path
import json,re
from . import paragraph_definition_training as source
from . import source_bound_training as quotes
from .acquisition import lease
from .auto_release.index_v2 import build_sharded_index,ShardedBM25Index
from .data_completion import binding,dump,verify_binding
from .selection_view import json_rows
from .training_data import TrainingData

VERSION='paragraph-definition-scope-v1'
TITLE_NEGATIVE=r'\b(?:psycholog\w*|mental health|psychiatr\w*|human health|clinical|therap\w*|medicin\w*)\b'


def reasons(q):
    subject=q['subject'];key=source.subject_key(subject);result=[]
    if re.search(r'\b(?:is|are|was|were|which|that|who|has|have|had|refers|defined)\b',subject,re.I):result.append('subject_contains_finite_or_relative_clause')
    if re.search(r'\b(?:latter|former|aforementioned|above|below|following|preceding|same)\b',subject,re.I):result.append('unresolved_subject_referent')
    if re.search(r'\b(?:primarily|generally|usually|mainly|often|typically|commonly|specifically)\b',subject,re.I):result.append('subject_contains_predicate_adverb')
    outside=re.sub(r'\([^()]*\)','',subject)
    if re.search(r'\b[A-Z]{2,}[A-Za-z]*\b',outside):result.append('unexpanded_subject_acronym')
    if not any(len(w)>=3 and not w.isupper()for w in re.findall(r'[A-Za-z]+',re.sub(r'^(?:the|a|an|term|word)\s+','',key))):result.append('subject_not_a_standalone_term')
    if re.search(TITLE_NEGATIVE,q['source_attribution']['title'],re.I):result.append('human_health_or_psychological_source_scope')
    return sorted(set(result))


def prepare(root,config):
    cfg=json.loads(config.read_text())
    if cfg.get('schema_version')!=VERSION:raise ValueError('unknown definition scope')
    for key in ('source_manifest','retained_manifest'):verify_binding(root,cfg[key])
    sm=json.loads((root/cfg['source_manifest']['path']).read_text());scfg=json.loads((root/sm['config']['path']).read_text())
    if sm.get('extension',{}).get('schema_version')!=source.VERSION or scfg['retained_manifest']!=cfg['retained_manifest']:raise ValueError('retained source identity changed')
    source.verify_release(root,root/cfg['source_manifest']['path'])
    return cfg,sm


def derive(root,cfg,sm):
    base=(root/cfg['source_manifest']['path']).parent
    retained=TrainingData(root,cfg['retained_manifest'])
    try:old_ids={q['sample_id']for q in retained.qas};old_qa=retained.qas;old_c=list(retained.knowledge.values());old_m=retained.messages
    finally:retained.close()
    qas=list(json_rows(base/'evidence-qa-train.jsonl'));messages={x['sample_id']:x for x in json_rows(base/'messages-train.jsonl')};corpus={x['chunk_id']:x for x in json_rows(base/'knowledge.jsonl')}
    # Preservation is exact, never a bypass controlled by an arbitrary ID list.
    if [q for q in qas if q['sample_id']in old_ids]!=old_qa or [corpus[q['citation']['chunk_id']]for q in qas if q['sample_id']in old_ids]!=old_c or [messages[q['sample_id']]for q in qas if q['sample_id']in old_ids]!=old_m:raise ValueError('retained definitions changed')
    kept=[];decisions=[];counts=Counter()
    for q in qas:
        rs=[]if q['sample_id']in old_ids else reasons(q)
        decisions.append(dict(sample_id=q['sample_id'],retained=q['sample_id']in old_ids,status='quarantine'if rs else'accepted_auto',reasons=rs))
        if rs:counts.update(rs)
        else:kept.append(q)
    c=[corpus[q['citation']['chunk_id']]for q in kept];msgs=[messages[q['sample_id']]for q in kept];ids={q['sample_id']for q in kept}
    proofs=[p for p in json_rows(base/'source-proofs.jsonl')if p['sample_id']in ids]
    report=json.loads((base/'report.json').read_text());report.update(extension_version=VERSION,accepted_knowledge=len(c),evidence_qa_train=len(kept),messages_train=len(msgs),additional_training_groups=len(kept)-len(old_ids),accepted_source_units=len({q['source_family']for q in kept}),new_source_families=len({q['source_family']for q in kept if q['sample_id']not in old_ids}),languages=dict(Counter(r['language']for r in c)),scope_refinement=dict(version=VERSION,input_training_candidates=len(qas),excluded=len(qas)-len(kept),reasons=dict(counts),human_review_performed=False),candidate_definition_decisions=report.pop('explicit_definition_decisions'))
    return dict(corpus=c,qas=kept,messages=msgs,proofs=proofs,decisions=decisions,report=report)


def build(root,config,run_id):
    root=Path(root).resolve();config=Path(config).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid scoped definition run')
    with lease(root/'data/interim'/run_id/'_worker.lock'):
        cfg,sm=prepare(root,config);r=derive(root,cfg,sm)
        if not r['proofs']:raise ValueError('no new scoped definitions')
        out=root/'data/processed/source-bound-training'/run_id;out.mkdir(parents=True,exist_ok=False)
        for name,key in [('knowledge.jsonl','corpus'),('evidence-qa-train.jsonl','qas'),('messages-train.jsonl','messages'),('source-proofs.jsonl','proofs'),('scope-decisions.jsonl','decisions')]:source.emit(out/name,r[key])
        dump(out/'report.json',r['report']);build_sharded_index(out/'knowledge.jsonl',out/'index',corpus_sha256=binding(root,out/'knowledge.jsonl')['sha256'],n_shards=2,log=lambda _:None)
        refs=sm['inputs']+sm['outputs']+[cfg['source_manifest'],cfg['retained_manifest'],binding(root,config),binding(root,Path(__file__))];refs=list({x['path']:x for x in refs}.values())
        for ref in refs:verify_binding(root,ref)
        dump(out/'manifest.json',dict(schema_version=quotes.VERSION,extension=dict(schema_version=VERSION),run_id=run_id,config=binding(root,config),inputs=refs,outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],report=binding(root,out/'report.json')))
        return out/'manifest.json'


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();m=json.loads(path.read_text());base=path.parent
    if m.get('schema_version')!=quotes.VERSION or m.get('extension',{}).get('schema_version')!=VERSION:raise ValueError('unknown scoped release')
    for ref in m['inputs']+m['outputs']:verify_binding(root,ref)
    if binding(root,Path(__file__))not in m['inputs']:raise ValueError('frozen scope producer changed')
    if {str(p.relative_to(root))for p in base.rglob('*')if p.is_file()and p!=path}!={r['path']for r in m['outputs']}:raise ValueError('unbound scoped output')
    cfg,sm=prepare(root,root/m['config']['path']);r=derive(root,cfg,sm)
    for name,key in [('knowledge.jsonl','corpus'),('evidence-qa-train.jsonl','qas'),('messages-train.jsonl','messages'),('source-proofs.jsonl','proofs'),('scope-decisions.jsonl','decisions')]:
        if list(json_rows(base/name))!=r[key]:raise ValueError('scoped export replay differs')
    if json.loads((base/'report.json').read_text())!=r['report']:raise ValueError('scoped report differs')
    ids={c['chunk_id']for c in r['corpus']};index=ShardedBM25Index(base/'index')
    try:actual=[cid for db in index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')]
    finally:index.close()
    if len(actual)!=len(ids)or set(actual)!=ids or len(ids)!=len(r['qas']):raise ValueError('scoped index membership differs')
    return dict(status='ready',knowledge=len(ids),messages_train=len(r['messages']),additional=len(r['proofs']),retained=r['report']['retained_training_groups'],excluded=r['report']['scope_refinement']['excluded'],actual_index_members=len(actual),all_source_paragraphs_replayed=r['report']['source_paragraphs_scanned'],three_filter_replay='passed',human_review_performed=False,teacher_distillation=0,formal_R1_R4_completion=False)
