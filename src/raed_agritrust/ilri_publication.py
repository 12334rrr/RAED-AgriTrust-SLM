"""Edition-bound ILRI publication landing-page extraction into quarantine.

Only the observed primary article's fields are selected. Social descriptions,
related-publication teasers, site footers and publisher links are not abstracts
or grants. Source ranges reference Unicode characters in the complete HTML.
"""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .data_pipeline.contract import digest, text_hash
from .govuk_content import html_text

VERSION = 'ilri-publication-fields-v1'
VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
FIELDS = {'text-container':'abstract', 'citation':'citation', 'publication-authors':'authors',
          'date':'publication_date', 'type':'publication_type', 'accessibility':'accessibility'}


class Fields(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source=source;self.lines=[0];self.stack=[];self.fields=[];self.canonical=set();self.links=[]
        for i,c in enumerate(source):
            if c=='\n':self.lines.append(i+1)
        self.primary=0;self.primary_count=0;self.malformed=False

    def source_offset(self):
        line,column=self.getpos();return self.lines[line-1]+column

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);classes=set(attrs.get('class','').split());rels=set(attrs.get('rel','').split())
        if tag=='link' and 'canonical' in rels:self.canonical.add(attrs.get('href',''))
        in_main=any(t=='main' and a.get('id')=='content' for t,a,_,_ in self.stack)
        primary_start=tag=='article' and 'container' in classes and in_main and not self.primary
        if primary_start:self.primary=len(self.stack)+1;self.primary_count+=1
        field=None
        if self.primary:
            if tag=='h1':field='title'
            elif tag=='div':
                matches=[FIELDS[c]for c in classes if c in FIELDS]
                if len(matches)>1:self.malformed=True
                elif matches:field=matches[0]
            if tag=='a' and attrs.get('href'):
                self.links.append(dict(href=attrs['href'],source_start=self.source_offset(),rel=sorted(rels)))
        if tag not in VOID:self.stack.append((tag,attrs,self.source_offset(),field))

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)

    def handle_endtag(self,tag):
        if tag in VOID:return
        if not self.stack or self.stack[-1][0]!=tag:
            self.malformed=True
            return
        _,attrs,start,field=self.stack.pop();end=self.source.find('>',self.source_offset())+1
        if field:
            raw=self.source[start:end]
            self.fields.append(dict(name=field,source_span=dict(start=start,end=end,
                coordinate_system='raw_html_unicode_characters',sha256=text_hash(raw)),
                html=raw,text=html_text(raw)))
        if self.primary and len(self.stack)<self.primary:self.primary=0


def parse(source, *, canonical_url, source_path, source_sha256):
    """Preserve complete selected HTML; all output remains purpose-quarantined."""
    if text_hash(source)!=source_sha256:
        raise ValueError('UTF-8 source bytes changed before publication parsing')
    parser=Fields(source);parser.feed(source);parser.close();reasons=[]
    url=urlsplit(canonical_url)
    if url.scheme!='https' or url.netloc!='www.ilri.org' or not url.path.startswith('/knowledge/publications/') or url.query or url.fragment:
        raise ValueError('not an observed ILRI publication URL')
    if parser.canonical!={canonical_url}:reasons.append('canonical_identity_unresolved')
    if parser.malformed or parser.stack:reasons.append('html_structure_unresolved')
    if parser.primary_count!=1:reasons.append('primary_article_not_unique')
    selected={name:[f for f in parser.fields if f['name']==name]for name in ('title','abstract')}
    if len(selected['title'])!=1 or not selected['title'][0]['text']:reasons.append('title_not_unique')
    if len(selected['abstract'])!=1 or not selected['abstract'][0]['text']:reasons.append('abstract_not_unique_or_empty')
    # Do not silently flatten scientific markup or tables into accepted prose.
    import re
    if any(re.search(r'<(?:table|sup|sub|math|img|figure|blockquote)\b',f['html'],re.I)for f in parser.fields):
        reasons.append('scientific_media_or_quotation_structure_requires_review')
    links=[]
    for link in parser.links:
        target=urljoin(canonical_url,link['href']);u=urlsplit(target)
        if u.scheme in ('http','https') and not u.username and not u.password:
            links.append({**link,'url':target})
    title=selected['title'][0]['text'] if len(selected['title'])==1 else None
    abstract=selected['abstract'][0]['text'] if len(selected['abstract'])==1 else None
    return dict(schema_version=VERSION,record_id=digest([VERSION,canonical_url,source_sha256]),
        canonical_url=canonical_url,source_path=source_path,source_sha256=source_sha256,
        title=title,abstract=abstract,fields=parser.fields,observed_primary_article_links=links,
        source_complete_download=True,role='publication_landing_abstract_candidate_not_linked_fulltext',
        parse_status='fields_extracted' if not reasons else 'fields_need_review',parse_reasons=sorted(set(reasons)),
        rights={p:'yes' if p=='download' else 'unknown'for p in ('download','index','train','distill','redistribute','external_teacher')},
        license_scope='unreviewed_per_publication; site footer and external links grant no purpose here',
        human_review_performed=False,formal_R1=0,formal_R3=0,formal_R4=0)
