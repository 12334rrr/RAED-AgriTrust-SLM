"""Nonempty local evidence-use training under the autonomous release mandate.

Only predeclared, complete definition sentences from actual licensed research
are accepted. Answers are source-scoped quotations, not uncalibrated free QA.
No human/expert identity, teacher call or general truth estimate is invented.
"""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sqlite3

from .auto_release.licensed_articles import article_basis, verified_terms
from .auto_release.ledger_v2 import AutoLedger, build_v2_record, write_v2_ledger
from .auto_release.index_v2 import build_sharded_index, ShardedBM25Index
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, text_hash, normalize, row_hash
from .data_pipeline.store import Store
from .evaluation_reservations import load_active
from .knowledge_quality import safety_findings
from .reference_library import effective_parent, rights_check
from .selection_view import verify as verify_source, json_rows

VERSION = 'source-bound-training-v1'
SYSTEM = ('Answer the specific terminology question using only the supplied agricultural source. '
          'Preserve its scope and quote the complete definition with its source citation. '
          'Do not infer application advice or unstated conditions.')
NOTICE = ('可直接用于本机证据使用SFT和检索：确定规则抽取、逐篇许可复核；'
          '未进行专家审核、教师蒸馏或模型训练效果验收。')


class Plain(HTMLParser):
    def __init__(self):super().__init__();self.parts=[]
    def handle_data(self,s):self.parts.append(s)


def grant_check(root, evidence_ref):
    verify_binding(root,evidence_ref);e=json.loads((root/evidence_ref['path']).read_text())
    if e.get('schema_version')!='local-cc-by-training-terms-v1':raise ValueError('unknown training terms')
    texts={}
    for ref in e['pages']:
        verify_binding(root,ref);p=Plain();p.feed((root/ref['path']).read_text());texts[ref['url']]=' '.join(' '.join(p.parts).split()).casefold()
    legal=texts.get('https://creativecommons.org/licenses/by/4.0/legalcode.en','')
    ai=texts.get('https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/','')
    for phrase in ('reproduce and share the licensed material','produce, reproduce, and share adapted material','identification of the creator'):
        if phrase not in legal:raise ValueError('CC BY actual grant/attribution evidence missing')
    if 'all cc licenses require attribution'not in ai or 'for ai model training'not in ai:raise ValueError('actual training guidance missing')
    return e


def definition(row,spec,cfg):
    """Check a whole, bounded definition relation, never keyword similarity."""
    a,b=spec['start'],spec['end'];text=row['text'];subject=spec['subject']
    if type(a)is not int or type(b)is not int or not 0<=a<b<=len(text):raise ValueError('definition range')
    answer=text[a:b]
    if not cfg['min_definition_chars']<=len(answer)<=cfg['max_definition_chars']:raise ValueError('definition length')
    if a and not re.search(r'(?:[.!?]\s+|\n\n)[ \t]*$',text[:a]):raise ValueError('definition begins inside a sentence')
    if text[b:b+1]and not text[b].isspace():raise ValueError('definition ends inside a word')
    if not re.fullmatch(re.escape(subject)+r' (?:is defined as|refers to|is|are) (?:a|an|the) [^\n]+[.!?]',answer):raise ValueError('not the declared definition relation')
    if answer.count('(')!=answer.count(')')or answer.count('[')!=answer.count(']'):raise ValueError('incomplete definition/citation')
    if re.search(r'\d|\[|\b(?:should|must|recommend|apply|spray|dose|today|currently|may|might|could|not|unless|except)\b|\bet\s+al\.',answer,re.I):raise ValueError('unresolved numeric, uncertain or application claim')
    if re.search(r'(?:\b[A-Z]|Fig|Eq|etc|al)\.$',answer):raise ValueError('abbreviation is not sentence end')
    if safety_findings(text):raise ValueError('unsafe source context')
    if len(text)>4000 or row['language']!='en':raise ValueError('unsupported source context')
    return answer


def source_parent(root,row,handles):
    ref=row['context_metadata_provenance']['parent_reference']
    if ref['path']not in handles:handles[ref['path']]=sqlite3.connect(verify_source(root,ref).as_uri()+'?mode=ro',uri=True)
    db=handles[ref['path']];raw=db.execute('SELECT payload FROM records WHERE rid=?',(row['record_id'],)).fetchone()
    if raw is None:raise ValueError('missing original parent')
    parent=Store.unpack(raw[0]);expected=row['context_metadata_provenance']['parent_payload_sha256']
    if digest(parent)!=expected:raise ValueError('original parent hash differs')
    parent=effective_parent(parent,db);text=parent['content']['text'];a,b=row['char_start'],row['char_end']
    if (parent['source_hash']!=row['source_hash']or text_hash(text)!=row['doc_version']or
        not 0<=a<b<=len(text)or text[a:b]!=row['text']or text_hash(row['text'])!=row['text_sha256']):raise ValueError('original source span differs')
    if parent['record_type']!='document'or parent['metadata'].get('evidence_class')!='research_fulltext':raise ValueError('not original research')
    if parent['split']!='train'or parent['metadata'].get('benchmark_group')is not False or parent['metadata'].get('benchmark_or_eval_origin')is not False:raise ValueError('held-out or unknown origin')
    if safety_findings(text):raise ValueError('source-wide risk scope unresolved')
    return parent


def sample(row,spec,cfg,permission):
    answer=definition(row,spec,cfg);a,b=spec['start'],spec['end'];attr=row['source_attribution']
    cid=digest([VERSION,row['doc_id'],row['doc_version'],row['char_start']+a,row['char_start']+b])
    citation=dict(chunk_id=cid,parent_chunk_id=row['chunk_id'],doc_version=row['doc_version'],source_hash=row['source_hash'],
                  original_parent_span=[row['char_start']+a,row['char_start']+b],original_chunk_span=[a,b],coordinate_system='original_unicode_characters',source_url=attr['source_url'])
    question='According to the supplied agricultural source, what is “'+spec['subject']+'”?'
    metadata=dict(schema_version=VERSION,status='accepted_auto',review_basis=['official_source_checked','exact_span_checked','structured_rule_checked'],human_review_performed=False,
                  subject=spec['subject'],support_scope=cfg['support_scope'],factual_accuracy='not_measured',expert_verified=False,teacher_distillation=False,rights=permission)
    corpus=dict(chunk_id=cid,parent_chunk_id=row['chunk_id'],doc_id=row['doc_id'],record_id=row['record_id'],source_id=row['source_id'],source_family=row['source_family'],split='train',language='en',
                text=answer,text_sha256=text_hash(answer),doc_version=row['doc_version'],source_hash=row['source_hash'],upstream_locator=row['upstream_locator'],
                char_start=row['char_start']+a,char_end=row['char_start']+b,source_attribution=attr,license=row['license'],rights_decision_ref=permission['decision_ref'],
                conditions=dict(scope='Definition as reported in this source, not an agronomic recommendation',crop=None,region=None,growth_stage=None,null_reason='no application recommendation inferred; full source context is retained'),auto_release=metadata)
    qa=dict(sample_id=digest([VERSION,cid,question]),schema_version=VERSION,question=question,answer=answer,subject=spec['subject'],context=row['text'],citation=citation,
            source_attribution=attr,source_family=row['source_family'],split='train',decision='answer',auto_release=metadata)
    qa['three_filter_verdicts']=check_sample(qa,corpus,row,cfg)
    qa['row_sha256']=row_hash(qa)
    assistant=answer+'\n\nSource: '+attr['source_url']+'; original characters '+str(corpus['char_start'])+'–'+str(corpus['char_end'])+'.'
    context='Source: '+attr['title']+'\nAuthors: '+', '.join(attr['authors'])+'\nLicense: '+attr['license_url']+'\nContext:\n'+row['text']
    message=dict(sample_id=qa['sample_id'],schema_version=VERSION,split='train',messages=[dict(role='system',content=SYSTEM),dict(role='user',content=question+'\n\n'+context),dict(role='assistant',content=assistant)],evidence_sample_id=qa['sample_id'],source_family=row['source_family'],human_review_performed=False,teacher_distillation=False)
    message['row_sha256']=row_hash(message)
    return corpus,qa,message


def check_sample(qa,corpus,source,cfg):
    c=qa['citation'];a,b=c['original_chunk_span'];subject=qa['subject']
    spec=dict(subject=subject,start=a,end=b);expected=definition(source,spec,cfg)
    if qa['context']!=source['text']or qa['answer']!=expected or corpus['text']!=expected:raise ValueError('answer/context is not the exact complete definition')
    if qa['question']!='According to the supplied agricultural source, what is “'+subject+'”?':raise ValueError('question relation changed')
    if c['parent_chunk_id']!=source['chunk_id']or c['chunk_id']!=corpus['chunk_id']or c['doc_version']!=source['doc_version']or c['source_hash']!=source['source_hash']:raise ValueError('citation version changed')
    if c['original_parent_span']!=[source['char_start']+a,source['char_start']+b]or [corpus['char_start'],corpus['char_end']]!=c['original_parent_span']:raise ValueError('citation coordinate changed')
    if qa['split']!='train'or corpus['split']!='train'or qa['source_family']!=source['source_family']or qa.get('decision')!='answer':raise ValueError('conditions/split changed')
    rights=qa['auto_release']['rights']
    if any(rights['purposes'].get(p,{}).get('eligible')is not True for p in ('index','train'))or not rights.get('decision_ref'):raise ValueError('unproven source purpose')
    for x in (qa['auto_release'],corpus['auto_release']):
        if x.get('human_review_performed')is not False or x.get('expert_verified')is not False or x.get('teacher_distillation')is not False:raise ValueError('false expert or teacher identity')
    return {k:dict(passed=True,version=VERSION,basis=basis)for k,basis in [('evidence_grounding','Complete definition is an exact source quotation for this subject and version'),('consistency','Frozen question relation, source scope, entity and complete conditions replayed'),('format_safety','Bounded low-risk definition; split, permissions and attribution checked')]}


def build(root,config_path,run_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve();cfg=json.loads(config_path.read_text())
    if cfg.get('schema_version')!=VERSION or not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid training release config')
    out=root/'data/processed/source-bound-training'/run_id;out.mkdir(parents=True,exist_ok=False)
    refs=[binding(root,p)for p in(config_path,Path(__file__))];terms_current=grant_check(root,cfg['new_terms_evidence']);refs+=[cfg['new_terms_evidence']]+terms_current['pages']
    refs.append(cfg['source_reading_manifest']);verify_binding(root,cfg['source_reading_manifest']);sm=json.loads((root/cfg['source_reading_manifest']['path']).read_text())
    # All exported reading members/indices are frozen; selected sources below
    # additionally replay their own original parent, raw XML and license.
    for ref in sm['outputs']:verify_binding(root,ref)
    refs+=sm['outputs'];source_path=next(root/r['path']for r in sm['outputs']if r['path'].endswith('/records.jsonl'))
    terms_path=root/cfg['terms_evidence'];terms=verified_terms(root,terms_path);plan_path=root/cfg['article_plan'];objects={o['path']:o for o in json.loads(plan_path.read_text())['objects']}
    ledger_path=root/cfg['source_ledger'];original={r['source_id']:r for r in json.loads(ledger_path.read_text())['records']};refs += [binding(root,p)for p in(terms_path,plan_path,ledger_path)]
    reserved,rrefs=load_active(root);refs+=rrefs
    wanted={s['chunk_id']for s in cfg['definitions']};contexts={};total=0
    for row in json_rows(source_path):
        total+=1
        if row['chunk_id']in wanted:contexts[row['chunk_id']]=row
    if set(contexts)!=wanted:raise ValueError('declared definition source not in frozen reading members')
    dump(out/'source-contexts.json',contexts)
    sources=[];researched=[];source_errors={};handles={}
    try:
        for sid in sorted({r['source_id']for r in contexts.values()}):
            rows=[r for r in contexts.values()if r['source_id']==sid]
            try:
                old=original[sid]
                if rights_check(old,cfg['as_of']):raise ValueError('old source index/validity proof invalid')
                basis=article_basis(root,objects[rows[0]['upstream_locator']['path']],terms)
                if basis['license_name']!=cfg['allowed_license']:raise ValueError('only exact CC BY 4.0 training scope reviewed')
                for row in rows:
                    if row['consolidation_source_run']!=cfg['cohort']or row['license']!=basis['license_name']or row['source_hash']!=basis['article_sha256']or row['source_attribution']!=basis['attribution']:raise ValueError('source version, attribution or exact license conflict')
                    if row['source_family']in reserved or row['split']!='train':raise ValueError('reserved evaluation source family')
                    source_parent(root,row,handles)
                src=deepcopy(old);src['rights']={p:('yes'if p in ('download','index','train')else'unknown')for p in old['rights']};src['research_open_questions']=[]
                audit=dict(verdict_recheck=src['rights'],license_family='CC-BY',license_version='4.0',attribution_required=True,sharealike=False,noncommercial_only=False,ai_use_ban=False,revocable=False,actual_article_sha256=basis['article_sha256'],scope='Original licensed narrative only, local source-bound training with attribution. External teacher/model distribution not released.',article_basis=basis,training_terms=cfg['new_terms_evidence'],review_method='automatic exact primary license + original article version replay')
                ap=out/('rights-audit-'+sid+'.json');rp=out/('rights-research-'+sid+'.json');dump(ap,audit);dump(rp,src)
                sources.append(build_v2_record(src,audit,run_id=run_id,auto_identity='automatic-source-bound-training-v1',reviewed_at=cfg['as_of'],valid_until=terms['valid_until'],audit_rel=str(ap.relative_to(root)),audit_sha256=binding(root,ap)['sha256'],research_rel=str(rp.relative_to(root)),research_sha256=binding(root,rp)['sha256'],supersede_ref=cfg['source_ledger']+'#source_id='+sid));researched.append(src)
                for row in rows:refs.append(binding(root,root/row['upstream_locator']['path']))
                refs.append(binding(root,root/basis['metadata_ref']))
                refs.extend(binding(root,root/r['path'])for r in basis['terms'].values())
            except(ValueError,KeyError,OSError)as e:source_errors[sid]=str(e)
        dump(out/'sources.researched.json',dict(schema_version='1.0',records=researched));write_v2_ledger(root,out/'sources.auto-verified.json',sources,run_id=run_id,reviewed_at=cfg['as_of'])
        ledger=AutoLedger(root,[],str((out/'sources.researched.json').relative_to(root)),str((out/'sources.auto-verified.json').relative_to(root)))
        corpus=[];qas=[];messages=[];rejected=[];seen=set();subjects=set()
        for spec in cfg['definitions']:
            row=contexts[spec['chunk_id']]
            try:
                if row['source_id']in source_errors:raise ValueError(source_errors[row['source_id']])
                permission=ledger.decisions([row['source_id']]);c,q,msg=sample(row,spec,cfg,permission)
                if normalize(c['text'])in seen or spec['subject'].casefold()in subjects:raise ValueError('duplicate definition or question subject')
                seen.add(normalize(c['text']));subjects.add(spec['subject'].casefold());corpus.append(c);qas.append(q);messages.append(msg)
            except(ValueError,KeyError)as e:rejected.append(dict(parent_chunk_id=spec['chunk_id'],subject=spec['subject'],reason=str(e)))
        if not corpus or not qas or not messages:raise ValueError('required real knowledge/training roles are empty')
        for name,rows in [('knowledge.jsonl',corpus),('evidence-qa-train.jsonl',qas),('messages-train.jsonl',messages),('quarantined-definitions.jsonl',rejected)]:
            with(out/name).open('x')as f:
                for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
        build_sharded_index(out/'knowledge.jsonl',out/'index',corpus_sha256=binding(root,out/'knowledge.jsonl')['sha256'],n_shards=2,log=lambda _:None)
        report=dict(schema_version=VERSION,status='ready',notice=NOTICE,input_reading_rows_scanned=total,declared_definitions=len(cfg['definitions']),accepted_knowledge=len(corpus),evidence_qa_train=len(qas),messages_train=len(messages),quarantined_definitions=len(rejected),selected_original_chunks=len(contexts),accepted_source_articles=len({c['source_id']for c in corpus}),source_rights_audited=len(sources),source_errors=source_errors,language='en',human_review_performed=False,teacher_distillation=0,expert_verified=0,formal_R1_R4_completion=False,source_fact_accuracy=None,semantic_duplicate_recall=None,model_training_performed=False,quality_scope=cfg['support_scope'],role_status={k:'ready'for k in cfg['required_nonempty_roles']})
        dump(out/'report.json',report)
        for handle in handles.values():handle.close()
        handles={}
        for row in contexts.values():
            pref=row['context_metadata_provenance']['parent_reference'];refs.append(binding(root,verify_source(root,pref)))
        refs=list({r['path']:r for r in refs}.values())
        for ref in refs:verify_binding(root,ref)
        dump(out/'manifest.json',dict(schema_version=VERSION,run_id=run_id,inputs=refs,config=binding(root,config_path),outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],report=binding(root,out/'report.json'),required_nonempty_roles=cfg['required_nonempty_roles']))
        return out/'manifest.json'
    finally:
        for handle in handles.values():handle.close()


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();m=json.loads(path.read_text());base=path.parent
    if m.get('schema_version')!=VERSION:raise ValueError('unknown source-bound release')
    for ref in m['inputs']+m['outputs']:verify_binding(root,ref)
    bound={r['path']for r in m['outputs']}
    for name in ('knowledge.jsonl','evidence-qa-train.jsonl','messages-train.jsonl','source-contexts.json','sources.researched.json','sources.auto-verified.json','report.json'):
        if str((base/name).relative_to(root))not in bound:raise ValueError('unbound release file or relocated manifest')
    for p in (base/'index').glob('*'):
        if p.is_file()and str(p.relative_to(root))not in bound:raise ValueError('unbound actual index dependency')
    cfg=json.loads((root/m['config']['path']).read_text());grant_check(root,cfg['new_terms_evidence']);reserved,_=load_active(root)
    contexts=json.loads((base/'source-contexts.json').read_text());specs={digest([s['chunk_id'],s['subject']]):s for s in cfg['definitions']}
    ledger=AutoLedger(root,[],str((base/'sources.researched.json').relative_to(root)),str((base/'sources.auto-verified.json').relative_to(root)))
    plan={o['path']:o for o in json.loads((root/cfg['article_plan']).read_text())['objects']};terms=verified_terms(root,root/cfg['terms_evidence']);parents={};checked=set()
    try:
        corpus={};texts=set()
        for c in json_rows(base/'knowledge.jsonl'):
            if c['chunk_id']in corpus or normalize(c['text'])in texts:raise ValueError('duplicate accepted knowledge')
            corpus[c['chunk_id']]=c;texts.add(normalize(c['text']))
        qas=list(json_rows(base/'evidence-qa-train.jsonl'));messages=list(json_rows(base/'messages-train.jsonl'));by_message={x['sample_id']:x for x in messages}
        if not corpus or not qas or len(qas)!=len(messages)or len(by_message)!=len(messages):raise ValueError('empty or duplicate required training role')
        used=set();questions=set()
        for q in qas:
            source=contexts[q['citation']['parent_chunk_id']];spec=specs[digest([source['chunk_id'],q['subject']])]
            if source['source_family']in reserved:raise ValueError('frozen evaluation family')
            if source['source_id']not in checked:
                basis=article_basis(root,plan[source['upstream_locator']['path']],terms)
                if basis['license_name']!='CC-BY-4.0'or basis['article_sha256']!=source['source_hash']or basis['attribution']!=source['source_attribution']:raise ValueError('current exact source/license proof changed')
                checked.add(source['source_id'])
            source_parent(root,source,parents)
            expected_c,expected_q,expected_msg=sample(source,spec,cfg,ledger.decisions([source['source_id']]))
            cid=expected_c['chunk_id']
            if corpus.get(cid)!=expected_c or q!=expected_q or by_message.get(q['sample_id'])!=expected_msg:raise ValueError('actual corpus, QA, messages or three filters differ from replay')
            if q['question']in questions:raise ValueError('duplicate training question')
            questions.add(q['question']);used.add(cid)
        if used!=set(corpus):raise ValueError('unreferenced or missing knowledge')
        index=ShardedBM25Index(base/'index')
        try:actual=[cid for db in index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')]
        finally:index.close()
        if len(actual)!=len(set(actual))or set(actual)!=used:raise ValueError('actual index members differ')
        report=json.loads((root/m['report']['path']).read_text())
        if (report['accepted_knowledge'],report['evidence_qa_train'],report['messages_train'])!=(len(corpus),len(qas),len(messages)):raise ValueError('report counter differs from actual rows')
        if report['accepted_source_articles']!=len({c['source_id']for c in corpus.values()})or report.get('teacher_distillation')!=0 or report.get('human_review_performed')is not False or report.get('formal_R1_R4_completion')is not False:raise ValueError('unsupported report acceptance or attribution claim')
        return dict(status='ready',scope=VERSION,knowledge=len(corpus),evidence_qa_train=len(qas),messages_train=len(messages),actual_index_members=len(actual),actual_three_filter_replay='passed',human_review_performed=False,teacher_distillation=0,formal_R1_R4_completion=False,notice=NOTICE)
    finally:
        for handle in parents.values():handle.close()
