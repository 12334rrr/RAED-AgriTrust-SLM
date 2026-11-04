"""Extend actual terminology SFT with explicit, source-bound definitions.

No teacher, free answer generation or expert approval. Frozen paragraphs are
scanned in source order; the existing quotation contract and filters replay.
"""
from collections import Counter, OrderedDict
import json,re
from pathlib import Path
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit,parse_qsl

from . import source_bound_training as quotes
from . import paragraph_license_recovery as recovery
from . import typed_definition_training as typed
from .acquisition import lease
from .auto_release.index_v2 import build_sharded_index,ShardedBM25Index
from .auto_release.licensed_articles import article_basis,verified_terms
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import normalize,digest,text_hash
from .data_pipeline.jats import read,content
from .evaluation_reservations import load_active
from .paragraph_cpt import Heldout
from .paragraph_data import ParagraphData
from .paragraph_markup_scope import inspect_node
from .selection_view import json_rows
from .training_data import TrainingData

VERSION='paragraph-definition-training-v1'
RELATION=re.compile(r'(?:\A|(?<=[.!?])\s+)(?P<answer>(?P<subject>[A-Z][^.!?\n]{1,99}?) (?:is defined as|refers to) (?:a|an|the) [^.!?\n]+[.!?])(?=\s|$)')
ANAPHORA=re.compile(r'(?:We|It|They|This|These|Those|That|Our|Their|Its|Such|Here|There|However|Therefore|In|For|As|At|By|From|With|After|Before|During|According|Although|When|If)\b|The (?:present|current)\b')
NOTICE='完整AGROVOC定义与农业论文显式定义，可用于本机证据使用SFT和检索；原文逐字引用，不生成自由答案。不是专家事实认证、教师蒸馏或R1–R4正式验收。'


def subject_key(s):
    s=normalize(s).casefold();s=re.sub(r'^(?:the|a|an)\s+','',s);s=re.sub(r'^term\s+','',s)
    return ' '.join(re.findall(r'\w+',s))


def specifications(text):
    for m in RELATION.finditer(text):
        subject=m['subject'];bad=not re.fullmatch(r'[A-Z][A-Za-zα-ωΑ-Ω\s()\-‐–]+',subject)or len(subject.split())>12 or bool(ANAPHORA.match(subject))
        yield dict(subject=subject,start=m.start('answer'),end=m.end('answer')),('unresolved_subject'if bad else None)


def decision(row,spec,cfg,heldout,heldout_subjects,subjects,texts):
    """Complete quotation first; never trim away conditions or fix a value."""
    answer=quotes.definition(row,spec,cfg)
    if typed.RISK.search(answer)or re.search(r'\b(?:recommend\w*|appl(?:y|ied|ication)|prescri\w*)\b',answer,re.I):raise ValueError('unsafe_or_application_definition')
    key=subject_key(spec['subject']);h=text_hash(normalize(answer).casefold())
    if key in heldout_subjects or heldout.matches(answer):raise ValueError('heldout_definition_or_subject')
    if key in subjects:raise ValueError('existing_or_duplicate_subject')
    if h in texts:raise ValueError('existing_or_duplicate_definition')
    return answer,key,h


def source_check(root,cfg):
    ref=cfg['paragraph_manifest'];verify_binding(root,ref);m=json.loads((root/ref['path']).read_text())
    e_ref=cfg['paragraph_delivery'];verify_binding(root,e_ref);e=json.loads((root/e_ref['path']).read_text())
    if e['release']!=ref or m.get('license_recovery',{}).get('version')!=recovery.VERSION or m.get('formal_R1_granted')is not False:raise ValueError('not the audited paragraph release')
    log=e['logs']['_verify.log'];verify_binding(root,log);result,_=json.JSONDecoder().raw_decode((root/log['path']).read_text().lstrip())
    if result.get('status')!='ready' or result.get('formal_R1_R4_completion')is not False:raise ValueError('successful full source audit absent')
    for ref2 in m['inputs']+m['outputs']:verify_binding(root,ref2)
    if binding(root,Path(recovery.__file__))not in m['inputs']:raise ValueError('frozen paragraph producer differs')
    return m,m['inputs']+m['outputs']+[ref,e_ref,log],result


class Replay:
    def __init__(self,root,source,terms):self.root=root;self.source=source;self.terms=terms;self.cache=OrderedDict()

    def check(self,row):
        _,actual,right=self.source.row(row['chunk_id'])
        if actual!=row or row['split']!='train':raise ValueError('source row not an actual train member')
        proof=dict(right);identity=proof.pop('decision_id')
        if digest(proof)!=identity or any(right['purposes'].get(p)!='yes'for p in ('download','index','train'))or right['human_review_performed']is not False:raise ValueError('source purpose decision differs')
        path=row['upstream_locator']['path'];basis=right['basis']
        if path not in self.cache:
            md=json.loads((self.root/basis['metadata_ref']).read_text());url=urlsplit(md['xml_url'])
            obj=dict(path=path,format='jats',object_id=Path(path).name,url='https://pmc-oa-opendata.s3.amazonaws.com'+url.path,expected_sha256=row['source_hash'],expected_md5=dict(parse_qsl(url.query)).get('md5'),metadata_sha256=basis['metadata_sha256'],rights_evidence_refs=[basis['metadata_ref']],license_name=md['license_code'])
            fresh=article_basis(self.root,obj,self.terms)
            if fresh!=basis:raise ValueError('primary license/identity/attribution replay differs')
            raw=read(self.root/path);tree=ET.fromstring(raw['original_xml']);parsed,_,_,_=content(raw)
            title=tree.find('./front/article-meta/title-group/article-title')
            if title is None or inspect_node(title)['reasons']:raise ValueError('unresolved primary title markup')
            self.cache[path]=(parsed['text'],tree,basis);self.cache.move_to_end(path)
            if len(self.cache)>16:self.cache.popitem(last=False)
        text,tree,basis=self.cache[path];a,b=row['char_start'],row['char_end'];node=tree.find('.'+row['position']['xpath'][len('/article'):])
        if text_hash(text)!=row['doc_version']or text[a:b]!=row['text']or node is None or normalize(''.join(node.itertext()))!=row['text']or inspect_node(node)['reasons']:raise ValueError('raw paragraph/version/markup replay differs')
        return right


def rows_at(root,ref,name):
    verify_binding(root,ref);m=json.loads((root/ref['path']).read_text());r=next(x for x in m['outputs']if x['path'].endswith('/'+name));verify_binding(root,r)
    return list(json_rows(root/r['path'])),[ref,r]


def derive(root,cfg,source,retained,on_decision):
    reserved,rrefs=load_active(root);heldout=[];refs=list(rrefs)
    for name in ('evidence-qa-dev.jsonl','evidence-qa-test.jsonl'):
        rows,rr=rows_at(root,cfg['retained_manifest'],name);heldout+=rows;refs+=rr
    prior,rr=rows_at(root,cfg['prior_paper_manifest'],'evidence-qa-train.jsonl');refs+=rr
    hd=Heldout(heldout,cfg['additional_heldout_overlap']);hs={subject_key(r['subject'])for r in heldout}
    subjects={subject_key(r['subject'])for r in retained.qas+prior};texts={text_hash(normalize(r['answer']).casefold())for r in retained.qas+prior}
    terms=verified_terms(root,root/cfg['article_terms']['path']);replay=Replay(root,source,terms)
    corpus=list(retained.knowledge.values());qas=list(retained.qas);messages=list(retained.messages);proofs=[];counts=Counter();languages=Counter(r.get('language','en')for r in corpus);scanned=set();new_sources=set()
    for row in json_rows(source.base/'records.jsonl'):
        cid=row['chunk_id']
        if cid in scanned:raise ValueError('duplicate source paragraph')
        scanned.add(cid);d=dict(parent_chunk_id=cid,source_family=row['source_family'],definitions=[])
        if row['source_family']in reserved or row['split']!='train':raise ValueError('reserved or non-train source input')
        specs=list(specifications(row['text']))
        if not specs:counts['no_explicit_definition_relation']+=1
        for spec,bad in specs:
            item=dict(spec,status='quarantine')
            try:
                if bad:raise ValueError(bad)
                answer,key,h=decision(row,spec,cfg,hd,hs,subjects,texts)
            except ValueError as e:item['reason']=str(e);counts[item['reason']]+=1;d['definitions'].append(item);continue
            right=replay.check(row)
            permission=dict(decision_ref=cfg['paragraph_manifest']['path']+'#source_key='+right['source_key'],decision_id=right['decision_id'],license=row['license'],purposes={p:dict(eligible=right['purposes'][p]=='yes',source_verdict=right['purposes'][p])for p in right['purposes']},human_review_performed=False)
            c,q,msg=quotes.sample(row,spec,cfg,permission)
            subjects.add(key);texts.add(h);corpus.append(c);qas.append(q);messages.append(msg);new_sources.add(row['source_family']);languages[row['language']]+=1
            item.update(status='accepted_auto',sample_id=q['sample_id'],knowledge_chunk_id=c['chunk_id']);d['definitions'].append(item);counts['accepted_auto']+=1
            proofs.append(dict(sample_id=q['sample_id'],source_paragraph=cid,source_hash=row['source_hash'],source_path=row['upstream_locator']['path'],xpath=row['position']['xpath'],definition_span=q['citation']['original_parent_span'],text_sha256=text_hash(answer),source_rights_decision_id=right['decision_id'],source_family=row['source_family'],split='train'))
        on_decision(d)
    if len(scanned)!=source.n:raise ValueError('source scan count differs')
    return dict(corpus=corpus,qas=qas,messages=messages,proofs=proofs,refs=refs,counts=dict(counts),scanned=len(scanned),new_source_families=len(new_sources),languages=dict(languages),heldout_definitions=len(heldout),reserved_families=len(reserved),prior_paper_qa=len(prior))


def report_for(result,retained):
    n=len(result['qas']);additional=n-len(retained.qas)
    return dict(schema_version=quotes.VERSION,status='ready',notice=NOTICE,extension_version=VERSION,accepted_knowledge=n,evidence_qa_train=n,messages_train=n,retained_training_groups=len(retained.qas),additional_training_groups=additional,source_paragraphs_scanned=result['scanned'],explicit_definition_decisions=result['counts'],new_source_families=result['new_source_families'],accepted_source_units=len({q['source_family']for q in result['qas']}),source_units_label='来源族标识',languages=result['languages'],heldout_definitions=result['heldout_definitions'],reserved_families=result['reserved_families'],prior_paper_qa_excluded=result['prior_paper_qa'],human_review_performed=False,expert_verified=0,teacher_distillation=0,formal_R1_R4_completion=False,model_training_performed=False,source_fact_accuracy=None,semantic_duplicate_recall=None,role_status={k:'ready'for k in ('knowledge','evidence_qa','messages_train')})


def emit(path,rows):
    with path.open('x')as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')


def checked_config(root,path):
    cfg=json.loads(path.read_text())
    if cfg.get('schema_version')!=VERSION or cfg.get('teacher_distillation')is not False:raise ValueError('unknown definition protocol')
    for key in ('paragraph_manifest','paragraph_delivery','retained_manifest','prior_paper_manifest','article_terms'):verify_binding(root,cfg[key])
    return cfg


def build(root,config,run_id):
    root=Path(root).resolve();config=Path(config).resolve();cfg=checked_config(root,config)
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid definition run')
    with lease(root/'data/interim'/run_id/'_worker.lock'):
        _,refs,audit=source_check(root,cfg);typed.verify_release(root,root/cfg['retained_manifest']['path'])
        out=root/'data/processed/source-bound-training'/run_id;out.mkdir(parents=True,exist_ok=False);source=ParagraphData(root,cfg['paragraph_manifest']);retained=TrainingData(root,cfg['retained_manifest'])
        try:
            if (audit['knowledge'],audit['actual_index_members'])!=(source.n,source.n):raise ValueError('audited source inventory differs')
            with(out/'definition-decisions.jsonl').open('x')as f:r=derive(root,cfg,source,retained,lambda d:f.write(json.dumps(d,ensure_ascii=False,sort_keys=True)+'\n'))
            if not r['proofs']:raise ValueError('no new accepted definitions')
            for name,key in [('knowledge.jsonl','corpus'),('evidence-qa-train.jsonl','qas'),('messages-train.jsonl','messages'),('source-proofs.jsonl','proofs')]:emit(out/name,r[key])
            report=report_for(r,retained);dump(out/'report.json',report)
            build_sharded_index(out/'knowledge.jsonl',out/'index',corpus_sha256=binding(root,out/'knowledge.jsonl')['sha256'],n_shards=2,log=lambda _:None)
            refs+=r['refs']+[binding(root,p)for p in (config,Path(__file__),Path(quotes.__file__))]+[cfg[k]for k in ('retained_manifest','prior_paper_manifest','article_terms')]
            rm=json.loads((root/cfg['retained_manifest']['path']).read_text());refs+=rm['inputs']+rm['outputs']
            refs=list({x['path']:x for x in refs}.values())
            for ref in refs:verify_binding(root,ref)
            dump(out/'manifest.json',dict(schema_version=quotes.VERSION,extension=dict(schema_version=VERSION),run_id=run_id,config=binding(root,config),inputs=refs,outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],report=binding(root,out/'report.json')))
            return out/'manifest.json'
        finally:source.close();retained.close()


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();m=json.loads(path.read_text());base=path.parent
    if m.get('schema_version')!=quotes.VERSION or m.get('extension',{}).get('schema_version')!=VERSION:raise ValueError('unknown extended definition release')
    for ref in m['inputs']+m['outputs']:verify_binding(root,ref)
    if binding(root,Path(__file__))not in m['inputs']or binding(root,Path(quotes.__file__))not in m['inputs']:raise ValueError('definition producer changed')
    bound={x['path']for x in m['outputs']}
    if {str(p.relative_to(root))for p in base.rglob('*')if p.is_file()and p!=path}!=bound:raise ValueError('unbound or missing definition output')
    cfg=checked_config(root,root/m['config']['path']);_,_,audit=source_check(root,cfg);typed.verify_release(root,root/cfg['retained_manifest']['path'])
    source=ParagraphData(root,cfg['paragraph_manifest']);retained=TrainingData(root,cfg['retained_manifest']);decisions=json_rows(base/'definition-decisions.jsonl')
    def compare(d):
        if next(decisions,None)!=d:raise ValueError('complete definition decision replay differs')
    try:
        if audit['knowledge']!=source.n:raise ValueError('source population changed')
        r=derive(root,cfg,source,retained,compare)
        if next(decisions,None)is not None:raise ValueError('extra decisions')
        for name,key in [('knowledge.jsonl','corpus'),('evidence-qa-train.jsonl','qas'),('messages-train.jsonl','messages'),('source-proofs.jsonl','proofs')]:
            if list(json_rows(base/name))!=r[key]:raise ValueError('actual definition export differs: '+name)
        report=report_for(r,retained)
        if json.loads((base/'report.json').read_text())!=report:raise ValueError('actual report differs')
        ids={x['chunk_id']for x in r['corpus']};samples={x['sample_id']for x in r['qas']}
        if len(ids)!=len(r['corpus'])or len(samples)!=len(r['qas']):raise ValueError('duplicate release identifiers')
        index=ShardedBM25Index(base/'index')
        try:actual=[cid for db in index._connections()for cid, in db.execute('SELECT chunk_id FROM docs')]
        finally:index.close()
        if len(actual)!=len(ids)or set(actual)!=ids:raise ValueError('actual definition index members differ')
        return dict(status='ready',knowledge=len(ids),messages_train=len(samples),additional=len(r['proofs']),actual_index_members=len(actual),all_source_paragraphs_replayed=r['scanned'],three_filter_replay='passed',human_review_performed=False,teacher_distillation=0,formal_R1_R4_completion=False)
    finally:source.close();retained.close()
