"""Edition-bound HSE register fields for review, not complete labels or advice."""
from dataclasses import dataclass,field
from html import unescape
from html.parser import HTMLParser
import hashlib,re
from urllib.parse import urljoin,urlsplit,parse_qs
from .data_pipeline.contract import digest

VERSION='hse-register-source-candidates-v1'
HOST='secure.pesticides.gov.uk'
FIELDS={'Product Name:':'product_name','MAPP (Reg.) Number:':'mapp_number','Extent of Authorisation:':'territory','Authorisation Holder:':'holder','Marketing Company:':'marketing_company','Active Substance(s):':'active_substances','Formulation Type:':'formulation','Field of Use:':'field_of_use','Crops:':'crops','Amateur / Professional:':'user_class','LERAP Category:':'lerap','Aquatic Use:':'aquatic_use','Authorisation Level:':'authorisation_level','First Authorisation Date:':'first_authorisation_date','Product Expiry Date (notes):':'listed_product_expiry','Low Risk Product:':'low_risk_product','Aerial Use:':'aerial_use','Parallel Import:':'parallel_import','Replacement Products:':'replacement_products','Available Notices:':'available_notices'}


def normal(value):return ' '.join(value.split())


@dataclass
class Node:
    tag:str
    attrs:dict
    start:int
    inner_start:int
    end:int=0
    inner_end:int=0
    children:list=field(default_factory=list)
    parent:object=None

    def text(self):
        if self.tag in('script','style'):return ''
        return ''.join(c.text()if isinstance(c,Node)else c['text']for c in self.children)

    def descendants(self,tag):
        for child in self.children:
            if isinstance(child,Node):
                if child.tag==tag:yield child
                yield from child.descendants(tag)


class Document(HTMLParser):
    def __init__(self,data):
        if len(data)>2_000_000:raise ValueError('HSE page size cap')
        declarations=re.findall(br'(?:encoding|charset)\s*=\s*[\"\']?([A-Za-z0-9_-]+)',data[:1500],re.I)
        encodings={d.decode().lower().replace('_','-')for d in declarations}
        if len(encodings)>1 or encodings-{'utf-8','iso-8859-1','windows-1252'}:raise ValueError('ambiguous or unsupported HTML encoding')
        self.encoding=next(iter(encodings),'utf-8');self.source=data.decode(self.encoding,errors='strict');self.lines=[0]
        for m in re.finditer('\n',self.source):self.lines.append(m.end())
        self.root=Node('root',{},0,0,len(self.source),len(self.source));self.stack=[self.root];self.structure_warnings=[]
        super().__init__(convert_charrefs=False);self.feed(self.source);self.close()
        if len(self.stack)!=1:raise ValueError('unclosed source HTML structure')

    def position(self):
        line,column=self.getpos();return self.lines[line-1]+column

    def handle_starttag(self,tag,attrs):
        start=self.position();node=Node(tag,dict(attrs),start,start+len(self.get_starttag_text()),parent=self.stack[-1]);self.stack[-1].children.append(node)
        if tag in('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):
            node.end=node.inner_start;node.inner_end=node.inner_start
        else:self.stack.append(node)

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if self.stack[-1].tag==tag:self.handle_endtag(tag)

    def handle_endtag(self,tag):
        if self.stack[-1].tag!=tag:
            critical={'table','tr','td','th'}
            if tag in critical or any(n.tag in critical for n in self.stack):raise ValueError('misnested source field/table: '+tag)
            self.structure_warnings.append(dict(tag=tag,source_position=self.position(),scope='non_table_markup_only'))
            if tag not in [n.tag for n in self.stack]:return
            while self.stack[-1].tag!=tag:
                orphan=self.stack.pop();orphan.inner_end=self.position();orphan.end=self.position()
        node=self.stack.pop();node.inner_end=self.position();node.end=self.source.find('>',node.inner_end)+1
        if node.end<=node.inner_end:raise ValueError('unfinished source end tag')

    def data(self,raw,text):
        a=self.position();b=a+len(raw)
        if self.source[a:b]!=raw:raise ValueError('original HTML text coordinate drift')
        self.stack[-1].children.append(dict(text=text,source_span=[a,b],raw_surface=raw))

    def handle_data(self,data):self.data(data,data)
    def handle_entityref(self,name):self.data('&'+name+';',unescape('&'+name+';'))
    def handle_charref(self,name):self.data('&#'+name+';',unescape('&#'+name+';'))

    def evidence(self,node):
        a,b=node.inner_start,node.inner_end
        return dict(value=normal(node.text()),raw_surface=self.source[a:b],source_span=[a,b],coordinate_system='original_html_unicode_characters',encoding=self.encoding,tag=node.tag)


def official_link(base,href,kind):
    url=urljoin(base,href);p=urlsplit(url)
    if p.scheme!='https'or p.hostname!=HOST or p.username or p.password or p.port not in(None,443)or p.fragment:raise ValueError('non-public HSE evidence link')
    q=parse_qs(p.query,keep_blank_values=True)
    if kind=='product':
        if p.path.lower()!='/pestreg/getfullproduct.asp'or set(q)-{'productid','pageno','origin'}or not re.fullmatch('[0-9]{1,8}',q.get('productid',[''])[0]):raise ValueError('invalid observed product link')
    elif kind=='notice':
        if p.path.lower()!='/pestreg/getfile.asp'or set(q)!={'documentid','approvalno'}or not re.fullmatch('[0-9]{1,8}',q['documentid'][0])or not re.fullmatch('[0-9]{8}',q['approvalno'][0]):raise ValueError('invalid observed notice link')
    else:raise ValueError('unknown link kind')
    if any(len(v)!=1 for v in q.values()):raise ValueError('duplicate evidence URL parameter')
    return url


def product_links(data,base):
    doc=Document(data);links=[]
    for a in doc.root.descendants('a'):
        if 'getfullproduct.asp'not in a.attrs.get('href','').lower():continue
        url=official_link(base,a.attrs['href'],'product')
        if url not in links:links.append(url)
    return links


def parse_product(data,url):
    official_link(url,url,'product');doc=Document(data);fields={}
    for tr in doc.root.descendants('tr'):
        cells=[c for c in tr.children if isinstance(c,Node)and c.tag in('td','th')]
        if len(cells)!=2:continue
        key=normal(cells[0].text());name=FIELDS.get(key)
        if name:
            if name in fields:raise ValueError('duplicate HSE source field: '+name)
            if any(c.attrs.get('rowspan','1')!='1'or c.attrs.get('colspan','1')!='1'for c in cells):raise ValueError('merged field cell needs review')
            fields[name]=dict(doc.evidence(cells[1]),label_evidence=doc.evidence(cells[0]))
    required={'product_name','mapp_number','territory','active_substances','formulation','crops','listed_product_expiry','available_notices'}
    if required-set(fields):raise ValueError('missing register field: '+','.join(sorted(required-set(fields))))
    mapp=fields['mapp_number']['value'];name=fields['product_name']['value']
    if not re.fullmatch('[0-9]{4,5}',mapp):raise ValueError('invalid displayed MAPP number')
    headings=[normal(h.text())for h in doc.root.descendants('h1')]
    if headings!=[f'{name} ({mapp}) - Authorisation Details']:raise ValueError('page heading/field identity mismatch')
    notices=[]
    for a in doc.root.descendants('a'):
        if 'getfile.asp'not in a.attrs.get('href','').lower():continue
        link=official_link(url,a.attrs['href'],'notice');q=parse_qs(urlsplit(link).query)
        notices.append(dict(document_id=q['documentid'][0],notice_number=q['approvalno'][0],url=link,link_evidence=doc.evidence(a),notice_type='unresolved_until_document_review'))
    if len({r['document_id']for r in notices})!=len(notices):raise ValueError('duplicate notice link')
    expiry=fields['listed_product_expiry']['value'];source_sha=hashlib.sha256(data).hexdigest()
    return dict(schema_version=VERSION,artifact_kind='regulatory_register_metadata_not_complete_label',source_url=url,source_sha256=source_sha,product_id=parse_qs(urlsplit(url).query)['productid'][0],mapp_number=mapp,
                source_family='hse-product-name-'+digest(normal(name).casefold()),family_basis='Conservative identical displayed product-name grouping, not factual equivalence or completed semantic/version closure',split='test',source_role='evaluation_evidence_candidate_only',fields=fields,notices=notices,non_table_structure_warnings=doc.structure_warnings,
                listed_expiry_state='extension_placeholder_not_terminal_date'if expiry=='09/09/2099'else'listed_date_not_verified_current_use_expiry',current_authorisation_status='not_established',field_application_dose=None,phi_days=None,complete_label=False,expert_review_status='none',formal_R1=False,formal_R4=False,
                limitations=['Register concentrations are not application doses. Product expiry is not necessarily crop/use or sale/storage/use expiry.','GB/NI and replacement/withdrawal/amendment histories retained; observed listing is not proof of current lawful use.','No label claim, PHI, dosage gold, semantic independence or calibrated quality is inferred from fields.'])
