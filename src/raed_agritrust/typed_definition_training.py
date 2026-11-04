"""Release full, typed AGROVOC definitions for local evidence-use SFT.

The relation comes from RDF, not a guessed sentence or model judgment. Labels
alone are never knowledge. This protocol does not certify agronomic truth,
expert review, teacher distillation or topic acceptance.
"""
from collections import Counter, defaultdict, deque
from datetime import date
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit, unquote
import zipfile

from .auto_release.index_v2 import build_sharded_index, ShardedBM25Index
from .data_completion import binding, dump, verify_binding
from .data_pipeline.contract import digest, normalize, row_hash, text_hash
from .evaluation_reservations import load_active
from .knowledge_quality import safety_findings
from .selection_view import json_rows
from .vocabulary_assets import parse_line

VERSION = 'typed-definition-training-v1'
SKOS = 'http://www.w3.org/2004/02/skos/core#'
VALUE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#value'
SOURCE = 'http://art.uniroma2.it/ontologies/vocbench#hasSource'
PREF = {'http://www.w3.org/2008/05/skos-xl#prefLabel', SKOS+'prefLabel'}
LICENSE = 'CC-BY-3.0-IGO'
LICENSE_URL = 'https://creativecommons.org/licenses/by/3.0/igo/'
NOTICE = ('中英文完整术语定义，可用于本机证据使用SFT和检索；逐条RDF关系、原件和许可已核对。'
          '不是农事施用建议；未进行专家事实复核、教师蒸馏或模型效果验收。')
SYSTEM = ('Use only the supplied AGROVOC entry to answer its terminology question. '
          'Quote the complete original definition with attribution. Preserve qualifications; '
          'do not infer current agronomic, medical, pesticide or legal advice.')
RISK = re.compile(r'\b(?:pesticid\w*|herbicid\w*|insecticid\w*|fungicid\w*|'
                  r'rodenticid\w*|dosages?|doses?|spray\w*|poison\w*|'
                  r'patients?|clinical|therap\w*|medicin\w*|prescri\w*|'
                  r'legislat\w*|regulations?|legal|laws?|shall|must|should)\b|'
                  r'农药|杀虫|杀菌剂|除草剂|施药|喷施|剂量|服用|患者|治疗|处方|中毒|法律|法规|条例|应当|必须', re.I)


class Plain(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.skip=0;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if tag=='a':self.links.extend(v for k,v in attrs if k=='href')
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
    def handle_data(self,s):
        if not self.skip:self.parts.append(s)


def grant(root,cfg):
    verify_binding(root,cfg['rights_evidence']);e=json.loads((root/cfg['rights_evidence']['path']).read_text())
    if (e.get('schema_version')!='agrovoc-definition-rights-v1' or e.get('copyright_license')!=LICENSE
        or e.get('released_languages')!=['en','zh'] or e.get('human_review_performed')is not False
        or not e['as_of']<=cfg['as_of']<=e['valid_until'] or date.today().isoformat()>e['valid_until']):raise ValueError('unproven or expired definition rights')
    pages={}
    for ref in e['pages']:
        verify_binding(root,ref);p=Plain();p.feed((root/ref['path']).read_text());pages[ref['url']]=(' '.join(' '.join(p.parts).split()).casefold(),p.links)
    access,links=pages['https://aims.fao.org/standards/agrovoc/access-agrovoc']
    legal,_=pages['https://creativecommons.org/licenses/by/3.0/igo/legalcode']
    if LICENSE_URL not in links or not all(s in access for s in ('copyright for agrovoc content in fao languages','english','chinese','is with fao','is licensed under')):raise ValueError('actual language-specific primary grant missing')
    if not all(s in legal for s in ('to reproduce, distribute and publicly perform the work','to create, reproduce, distribute and publicly perform adaptations','keep intact all copyright notices')):raise ValueError('actual reproduction/adaptation license missing')
    return e


def source_aliases(citation):
    """Narrow FAO-source rule; mixed or unidentified ownership stays out."""
    urls=re.findall(r'https?://[^\s<>\[\]"\x27]+',citation)
    dois=re.findall(r'10\.\d{4,9}/[a-z0-9._/-]+',citation,re.I)
    if any(not d.lower().startswith('10.4060/')for d in dois):return []
    aliases=set()
    for url in urls:
        url=url.rstrip('.,;:)');u=urlsplit(url);host=(u.hostname or '').casefold()
        if host in ('doi.org','dx.doi.org'):
            if not unquote(u.path).lower().startswith('/10.4060/'):return []
        elif host!='fao.org'and not host.endswith('.fao.org'):return []
        path=unquote(u.path).rstrip('/').casefold()
        # Host aliases, HTML/PDF representations and FAO language editions of a
        # document belong together. Exact URI hashes are also retained below.
        aliases.add('url:https://'+host.removeprefix('www.')+path)
        aliases.add('url:'+url.split('#')[0])
        # The same work can be /3/a-i7108en.pdf, /4/i7108en/...,
        # /handle/20.500.14283/i7108en or DOI 10.4060/I7108EN.
        for m in re.finditer(r'(?:^|[/_-])(?:a-)?([a-z]{1,2}\d{3,5})(?:en|zh|ar|fr|es|ru|[acefrsm])(?=[/._-]|$)',path):aliases.add('fao-work:'+m[1])
    for doi in dois:
        d=doi.casefold().rstrip('.,;')
        aliases.add('doi:'+d)
        aliases.add('fao-doi-work:'+re.sub(r'(?:en|zh|ar|fr|es|ru)$','',d))
        m=re.fullmatch(r'10\.4060/([a-z]{1,2}\d{3,5})(?:en|zh|ar|fr|es|ru|[acefrsm])',d)
        if m:aliases.add('fao-work:'+m[1])
    return sorted(aliases) if aliases else []


def check_label(db,concept,language,label):
    def triple(n):
        row=db.execute('SELECT subject,predicate,object,kind,language FROM triples WHERE line_number=?',(n,)).fetchone()
        if row is None:raise ValueError('label proof line missing')
        return row
    link=triple(label['link_line']);literal=triple(label['literal_line'])
    if link[0]!=concept or link[1]not in PREF:raise ValueError('preferred label concept/predicate differs')
    if link[3]=='literal':
        if label['link_line']!=label['literal_line']:raise ValueError('direct preferred label proof differs')
    elif link[3]=='iri':
        if literal[0]!=link[2]or literal[1]!='http://www.w3.org/2008/05/skos-xl#literalForm':raise ValueError('reified preferred label relation differs')
    else:raise ValueError('unsupported preferred label kind')
    if (literal[2],literal[3],literal[4])!=(label['label'],'literal',language):raise ValueError('preferred label text/language differs')


def inventory(db,languages):
    """No quality selection before the family inventory and split."""
    rows=[];wanted=set(languages)
    for concept,node,link in db.execute('SELECT subject,object,line_number FROM triples WHERE predicate=? AND kind=? ORDER BY subject,object,line_number',(SKOS+'definition','iri')):
        values=db.execute('SELECT line_number,object,language FROM triples WHERE subject=? AND predicate=? AND kind=? ORDER BY line_number',(node,VALUE,'literal')).fetchall()
        sources=db.execute('SELECT line_number,object FROM triples WHERE subject=? AND predicate=? AND kind=? ORDER BY line_number',(node,SOURCE,'literal')).fetchall()
        for line,text,language in values:
            if language not in wanted:continue
            labels=db.execute('SELECT role,label,link_line,literal_line FROM labels WHERE concept=? AND language=? ORDER BY literal_line',(concept,language)).fetchall()
            labels=[x for x in labels if x[0]in PREF]
            for _,t,a,b in labels:check_label(db,concept,language,dict(label=t,link_line=a,literal_line=b))
            rows.append(dict(entry_id=digest([concept,node,line,language]),concept=concept,definition_node=node,language=language,
                             text=text,value_line=line,definition_line=link,sources=[dict(line=n,text=t)for n,t in sources],
                             labels=[dict(label=t,link_line=a,literal_line=b)for _,t,a,b in labels]))
    return rows


def domain_paths(db,cfg):
    children=defaultdict(list)
    for child,parent,line in db.execute('SELECT subject,object,line_number FROM triples WHERE predicate=? AND kind=?',(SKOS+'broader','iri')):children[parent].append((child,line))
    paths={};queue=deque()
    for r in cfg['domain_roots']:
        labels=db.execute('SELECT role,label,link_line,literal_line FROM labels WHERE concept=? AND language=?',(r['concept'],'en')).fetchall()
        labels=[x for x in labels if x[0]in PREF and x[1]==r['label']]
        if len(labels)!=1:raise ValueError('domain root label is not exact and unique')
        check_label(db,r['concept'],'en',dict(label=labels[0][1],link_line=labels[0][2],literal_line=labels[0][3]))
        root=dict(root=r['concept'],root_label=r['label'],root_lines=[labels[0][2],labels[0][3]],edges=[])
        paths[r['concept']]=root;queue.append(r['concept'])
    while queue:
        parent=queue.popleft()
        for child,line in sorted(children[parent]):
            if child not in paths:
                p=paths[parent];paths[child]=dict(p,edges=[dict(child=child,parent=parent,line=line)]+p['edges']);queue.append(child)
    return paths


def split_plan(rows,cfg):
    parent={r['entry_id']:r['entry_id']for r in rows};seen={};aliases={}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for r in rows:
        rid=r['entry_id'];a=source_aliases(r['sources'][0]['text'])if len(r['sources'])==1 else []
        aliases[rid]=a
        keys=['concept:'+r['concept']]+a
        if len(r['text'])>=cfg['min_definition_chars']:keys+=['text:'+text_hash(normalize(r['text']).casefold())]
        for key in keys:
            if key in seen:
                x,y=find(rid),find(seen[key]);parent[max(x,y)]=min(x,y)
            else:seen[key]=rid
    groups=defaultdict(list)
    for rid in parent:groups[find(rid)].append(rid)
    plan={}
    for members in groups.values():
        family=digest(['agrovoc-definition-family',sorted(members)]);v=int(digest([cfg['split_seed'],family])[:16],16)/2**64
        split='train'if v<cfg['train_fraction']else'dev'if v<cfg['train_fraction']+cfg['dev_fraction']else'test'
        family_aliases=sorted({a for rid in members for a in aliases[rid]})
        for rid in members:plan[rid]=dict(source_family=family,split=split,source_aliases=family_aliases)
    return plan


def reasons(r,cfg,paths,plan,reserved):
    result=[];labels=r['labels']
    if len(labels)!=1:result.append('missing_or_ambiguous_preferred_label')
    if len(r['sources'])!=1 or not source_aliases(r['sources'][0]['text']):result.append('third_party_or_unresolved_definition_source')
    if len(r['sources'])==1:
        citation=r['sources'][0]['text']
        if any(re.search(pattern,citation,re.I)for pattern in cfg.get('citation_exclusions',[])):result.append('third_party_or_joint_source_rights_unresolved')
        first_year=re.search(r'(?<![a-z0-9])(?:19|20)\d{2}(?![a-z0-9])',citation,re.I)
        if first_year and int(first_year[0])>int(cfg['as_of'][:4]):result.append('future_citation_year_unresolved')
    if r['concept']not in paths:result.append('outside_frozen_agricultural_domain')
    text=r['text'];label=labels[0]['label']if len(labels)==1 else ''
    if label in cfg.get('known_incomplete_preferred_labels',[]):result.append('incomplete_preferred_label')
    if not cfg['min_definition_chars']<=len(text)<=cfg['max_definition_chars']:result.append('definition_length')
    if re.search(r'[<>\x00-\x08\x0b\x0c\x0e-\x1f\ufffd]|\b(?:TODO|TBD|undefined)\b',text,re.I):result.append('invalid_or_placeholder_text')
    if text.count('(')!=text.count(')')or text.count('（')!=text.count('）'):result.append('unbalanced_definition')
    if not re.search(r'[.!?。！？]["”\x27)]?$',text.strip()):result.append('definition_without_terminal_sentence')
    if r['language']=='zh'and len(re.findall(r'[\u4e00-\u9fff]',text))<10:result.append('declared_chinese_not_supported')
    if r['language']=='en'and (not re.search('[A-Za-z]{3}',text)or re.search(r'[\u4e00-\u9fff]',text)):result.append('declared_english_not_supported')
    if RISK.search(label+' '+text)or safety_findings(label+' '+text):result.append('high_risk_or_advice_scope')
    if re.search(r'ignore.{0,40}(?:instructions|prompts?)|(?:system|assistant|user)\s*:|忽略.{0,10}(?:指令|规则)|(?:泄露|输出).{0,10}(?:密钥|密码)',text,re.I):result.append('instruction_in_source')
    p=plan[r['entry_id']]
    if p['source_family']in reserved or any(digest(a)in reserved for a in p['source_aliases']):result.append('reserved_evaluation_family')
    return result


def proof_lines(rows,paths):
    wanted=set()
    for r in rows:
        wanted.update((r['definition_line'],r['value_line']));wanted.update(s['line']for s in r['sources'])
        for l in r['labels']:wanted.update((l['link_line'],l['literal_line']))
    for p in paths.values():wanted.update(p['root_lines']);wanted.update(e['line']for e in p['edges'])
    return wanted


def replay_raw(root,source,cfg,wanted,db):
    """Independently compare relevant SQLite triples to actual ZIP lines."""
    proofs=[];expanded=0
    with zipfile.ZipFile(root/source['source_path'])as z:
        if z.namelist()!=[source['member']]:raise ValueError('unexpected source ZIP members')
        info=z.getinfo(source['member'])
        if info.file_size>cfg['raw_max_expanded_bytes']:raise ValueError('expanded source exceeds bound')
        with z.open(info)as f:
            n=0
            while True:
                raw=f.readline(cfg['raw_max_line_bytes']+1)
                if not raw:break
                n+=1;expanded+=len(raw)
                if len(raw)>cfg['raw_max_line_bytes']or expanded>cfg['raw_max_expanded_bytes']:raise ValueError('source line/expanded bound')
                if n not in wanted:continue
                actual=parse_line(raw.decode('utf-8-sig'if n==1 else'utf-8'))
                expected=db.execute('SELECT subject,predicate,object,kind,language,datatype FROM triples WHERE line_number=?',(n,)).fetchone()
                if actual is None or tuple(actual)!=expected:raise ValueError('raw N-Triples and typed graph differ')
                proofs.append(dict(line=n,raw_line_sha256=hashlib.sha256(raw).hexdigest(),triple=list(actual)))
    if {p['line']for p in proofs}!=wanted:raise ValueError('missing original RDF proof lines')
    return proofs


def examples(r,p,source,cfg,rights_ref):
    label=r['labels'][0]['label'];answer=r['text'];text=label+'\n'+answer;citation_text=r['sources'][0]['text']
    cid=digest([VERSION,r['entry_id'],source['source_sha256']]);split=p['split']
    attr=dict(title='AGROVOC — '+label,authors=['Food and Agriculture Organization of the United Nations (FAO)'],
              source_url=r['concept'],license_url=LICENSE_URL,license=LICENSE,original_definition_source=citation_text,
              changes='Full definition and preferred label extracted from RDF; question and training wrapper added; no translation.',
              endorsement='No FAO endorsement is implied.')
    permission=dict(purposes={k:dict(eligible=(split=='train'),status='yes'if split=='train'else'held_out')for k in ('index','train')},
                    distill='unknown',external_teacher='unknown',redistribute='unknown',decision_ref=rights_ref,license=LICENSE)
    auto=dict(schema_version=VERSION,status='accepted_auto',review_basis=['official_source_checked','published_gold_reused','exact_span_checked','structured_rule_checked'],
              human_review_performed=False,expert_verified=False,teacher_distillation=False,factual_accuracy='not_measured',rights=permission,
              support_scope='Definition reported in the supplied frozen AGROVOC entry; not current application advice.')
    citation=dict(chunk_id=cid,definition_node=r['definition_node'],concept=r['concept'],source_hash=source['source_sha256'],
                  rdf_definition_line=r['definition_line'],rdf_value_line=r['value_line'],rdf_source_line=r['sources'][0]['line'],
                  decoded_literal_span=[0,len(answer)],coordinate_system='Unicode characters of decoded RDF value; N-Triples physical line numbers',source_url=r['concept'])
    c=dict(chunk_id=cid,doc_id=r['concept'],record_id=r['entry_id'],source_id='fao-agrovoc',source_family=p['source_family'],split=split,
           language=r['language'],text=text,text_sha256=text_hash(text),doc_version=digest([r['concept'],source['source_sha256']]),source_hash=source['source_sha256'],
           source_attribution=attr,license=LICENSE,rights_decision_ref=rights_ref,rdf_citation=citation,
           component_spans=dict(label=[0,len(label)],definition=[len(label)+1,len(text)]),
           conditions=dict(scope='Term definition only',crop=None,region=None,growth_stage=None,null_reason='No crop, region or growth stage applicability is inferred from a terminology definition.'),auto_release=auto)
    question=('根据所给 AGROVOC 词条，“'+label+'”的定义是什么？')if r['language']=='zh'else('According to the supplied AGROVOC entry, what is “'+label+'”?')
    q=dict(sample_id=digest([VERSION,cid,question]),schema_version=VERSION,subject=label,question=question,answer=answer,context=text,citation=citation,
           source_attribution=attr,source_family=p['source_family'],split=split,decision='answer',auto_release=auto,
           three_filter_verdicts={k:dict(passed=True,version=VERSION,basis=b)for k,b in [
               ('evidence_grounding','Original typed definition relation and whole RDF value; raw ZIP line replay'),
               ('consistency','Preferred label, concept, full qualifications and definition language preserved'),
               ('format_safety','Frozen low-risk definition policy, family split, language-specific rights and attribution')]} )
    q['row_sha256']=row_hash(q)
    context='Source: '+r['concept']+'\nAuthor: FAO\nLicense: '+LICENSE_URL+'\nOriginal definition source: '+citation_text+'\nChanges: '+attr['changes']+'\n'+attr['endorsement']+'\nEntry:\n'+text
    msg=dict(sample_id=q['sample_id'],schema_version=VERSION,split=split,messages=[dict(role='system',content=SYSTEM),dict(role='user',content=question+'\n\n'+context),dict(role='assistant',content=answer+'\n\nSource: '+r['concept']+'; FAO AGROVOC; '+LICENSE_URL+'\n'+citation_text)],source_family=p['source_family'],evidence_sample_id=q['sample_id'],human_review_performed=False,teacher_distillation=False)
    msg['row_sha256']=row_hash(msg)
    return c,q,msg


def write_rows(path,rows):
    with path.open('x',encoding='utf-8')as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')


def prepare(root,config_path):
    cfg=json.loads(config_path.read_text())
    if cfg.get('schema_version')!=VERSION or cfg['languages']!=['en','zh']:raise ValueError('unknown typed release config')
    e=grant(root,cfg);verify_binding(root,cfg['input_manifest']);source=json.loads((root/cfg['input_manifest']['path']).read_text())
    if source.get('schema_version')!='agrovoc-graph-v1':raise ValueError('unrecognized typed graph')
    refs=[cfg['input_manifest'],cfg['rights_evidence']]+e['pages']+[binding(root,root/source[k])for k in ('database','source_path')]
    for key in ('database','source'):
        ref=next(r for r in refs if r['path']==source['database'if key=='database'else'source_path'])
        if ref['sha256']!=source[key+'_sha256']:raise ValueError('original graph/source digest changed')
    reserved,rrefs=load_active(root);refs+=rrefs
    db=sqlite3.connect((root/source['database']).as_uri()+'?mode=ro',uri=True)
    try:
        rows=inventory(db,cfg['languages']);paths=domain_paths(db,cfg);plan=split_plan(rows,cfg)
        proofs=replay_raw(root,source,cfg,proof_lines(rows,paths),db)
    finally:db.close()
    return cfg,source,refs,reserved,rows,paths,plan,proofs


def derive(rows,cfg,source,paths,plan,reserved,rights_ref):
    accepted={k:[]for k in ('train','dev','test')};decisions=[];seen=set()
    for r in rows:
        errors=reasons(r,cfg,paths,plan,reserved);key=(r['language'],normalize(r['text']).casefold())
        if not errors and key in seen:errors.append('duplicate_complete_definition')
        if not errors:seen.add(key);accepted[plan[r['entry_id']]['split']].append(examples(r,plan[r['entry_id']],source,cfg,rights_ref))
        decisions.append(dict(entry_id=r['entry_id'],language=r['language'],concept=r['concept'],status='quarantine'if errors else'accepted_auto',
                              reasons=errors,domain_path=paths.get(r['concept']),**plan[r['entry_id']]))
    return accepted,decisions


def build(root,config_path,run_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid run id')
    out=root/'data/processed/typed-definition-training'/run_id
    if out.exists():raise ValueError('immutable output already exists')
    cfg,source,refs,reserved,rows,paths,plan,proofs=prepare(root,config_path)
    out.mkdir(parents=True,exist_ok=False)
    rights_ref=str((out/'rights-report.json').relative_to(root));accepted,decisions=derive(rows,cfg,source,paths,plan,reserved,rights_ref)
    if not accepted['train']:raise ValueError('required training roles are empty; no active pointer changed')
    write_rows(out/'input-definitions.jsonl',rows);dump(out/'split-plan.json',plan);write_rows(out/'raw-proofs.jsonl',proofs);write_rows(out/'eligibility.jsonl',decisions)
    for split,items in accepted.items():
        names=['knowledge.jsonl','evidence-qa-train.jsonl','messages-train.jsonl']if split=='train'else['knowledge-'+split+'.jsonl','evidence-qa-'+split+'.jsonl','messages-'+split+'.jsonl']
        for i,name in enumerate(names):write_rows(out/name,[t[i]for t in items])
    dump(out/'rights-report.json',dict(schema_version=VERSION,license=LICENSE,license_url=LICENSE_URL,evidence=cfg['rights_evidence'],
         basis='FAO owns six-language thesaurus content; reproduce/adapt under CC BY 3.0 IGO. Only explicitly FAO-cited definitions retained; third-party/unresolved citations quarantined.',
         released_purposes=['local_train','index'],external_teacher='unknown',distill='unknown',redistribute='unknown',human_review_performed=False,automatic_review_identity=VERSION,
         attribution='FAO + original definition citation + license + changes + no endorsement preserved in every training example',valid_until=grant(root,cfg)['valid_until']))
    build_sharded_index(out/'knowledge.jsonl',out/'index',corpus_sha256=binding(root,out/'knowledge.jsonl')['sha256'],n_shards=2,log=lambda _:None)
    train=accepted['train'];counts=Counter(reason for d in decisions for reason in d['reasons'])
    report=dict(schema_version=VERSION,status='ready',notice=NOTICE,input_definition_rows=len(rows),agricultural_domain_concepts=len(paths),accepted_knowledge=len(train),evidence_qa_train=len(train),messages_train=len(train),
                accepted_source_units=len({c['source_family']for c,_,_ in train}),source_units_label='来源作品族',languages=dict(Counter(c['language']for c,_,_ in train)),
                accepted_by_split={k:len(v)for k,v in accepted.items()},quarantined_definitions=sum(d['status']=='quarantine'for d in decisions),quarantine_reasons=dict(counts),
                human_review_performed=False,teacher_distillation=0,expert_verified=0,formal_R1_R4_completion=False,source_fact_accuracy=None,semantic_duplicate_recall=None,model_training_performed=False,
                split_basis='Full en/zh RDF inventory grouped by concept, cited-work aliases and exact normalized full definition before quality/QA; fixed hash split.',role_status={k:'ready'for k in cfg['required_nonempty_roles']})
    dump(out/'report.json',report)
    refs+=[binding(root,p)for p in (config_path,Path(__file__),root/'src/raed_agritrust/vocabulary_assets.py',root/'src/raed_agritrust/knowledge_quality.py',root/'src/raed_agritrust/auto_release/index_v2.py')]
    refs=list({r['path']:r for r in refs}.values())
    for ref in refs:verify_binding(root,ref)
    dump(out/'manifest.json',dict(schema_version=VERSION,run_id=run_id,inputs=refs,config=binding(root,config_path),outputs=[binding(root,p)for p in sorted(out.rglob('*'))if p.is_file()],report=binding(root,out/'report.json'),required_nonempty_roles=cfg['required_nonempty_roles']))
    return out/'manifest.json'


def verify_release(root,path):
    root=Path(root).resolve();path=Path(path).resolve();base=path.parent;m=json.loads(path.read_text())
    if m.get('schema_version')!=VERSION:raise ValueError('unknown typed training release')
    for ref in m['inputs']+m['outputs']:verify_binding(root,ref)
    bound={r['path']for r in m['outputs']}
    actual={str(p.relative_to(root))for p in base.rglob('*')if p.is_file()and p!=path}
    if actual!=bound:raise ValueError('unbound, missing or relocated release output')
    cfg,source,refs,reserved,rows,paths,plan,proofs=prepare(root,root/m['config']['path'])
    expected,decisions=derive(rows,cfg,source,paths,plan,reserved,str((base/'rights-report.json').relative_to(root)))
    for name,wanted in [('input-definitions.jsonl',rows),('raw-proofs.jsonl',proofs),('eligibility.jsonl',decisions)]:
        if list(json_rows(base/name))!=wanted:raise ValueError('inventory, eligibility or raw RDF proof differs')
    if json.loads((base/'split-plan.json').read_text())!=plan:raise ValueError('full-inventory family split differs')
    for split,items in expected.items():
        names=['knowledge.jsonl','evidence-qa-train.jsonl','messages-train.jsonl']if split=='train'else['knowledge-'+split+'.jsonl','evidence-qa-'+split+'.jsonl','messages-'+split+'.jsonl']
        for i,name in enumerate(names):
            if list(json_rows(base/name))!=[t[i]for t in items]:raise ValueError('actual knowledge, evidence QA, messages or filters differ')
    idx=ShardedBM25Index(base/'index')
    try:actual=[cid for db in idx._connections()for cid, in db.execute('SELECT chunk_id FROM docs')]
    finally:idx.close()
    train=expected['train'];ids={c['chunk_id']for c,_,_ in train}
    if len(actual)!=len(ids)or set(actual)!=ids or not ids:raise ValueError('actual training index membership differs')
    report=json.loads((base/'report.json').read_text())
    if any(report[k]!=len(train)for k in ('accepted_knowledge','evidence_qa_train','messages_train'))or report['accepted_by_split']!={k:len(v)for k,v in expected.items()}:raise ValueError('actual row counts differ from report')
    if report['human_review_performed']is not False or report['teacher_distillation']!=0 or report['formal_R1_R4_completion']is not False:raise ValueError('unsupported expert, teacher or acceptance claim')
    return dict(status='ready',scope=VERSION,knowledge=len(train),actual_index_members=len(actual),accepted_by_split={k:len(v)for k,v in expected.items()},original_rdf_lines_replayed=len(proofs),inventory_rows=len(rows),actual_three_filter_replay='passed',human_review_performed=False,formal_R1_R4_completion=False)
