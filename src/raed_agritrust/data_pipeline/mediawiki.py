"""Lossless current XML reader and non-executing MySQL INSERT reader.

Wikitext is retained verbatim: templates/tables/units are never regex-deleted.
This is a source-text view, not a claim that unresolved templates were rendered.
"""
from __future__ import annotations
import bz2
import gzip
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

from .contract import normalize

VERSION = "mediawiki-lossless-v1"
SELECTION_VERSION = "mediawiki-body-selection-v2"


def pages(path: Path, *, max_page_chars=16*1024*1024):
    opener = bz2.open if path.name.endswith('.bz2') else gzip.open if path.name.endswith('.gz') else open
    parser = ET.XMLPullParser(events=('start','end'))
    stack, namespace, ordinal, tail = [], None, 0, b''
    with opener(path, 'rb') as f:
        while block := f.read(1024*1024):
            if re.search(br'<!\s*(DOCTYPE|ENTITY)', tail+block, re.I):
                raise ValueError('unsafe XML declaration')
            tail = block[-64:]
            parser.feed(block)
            for event, elem in parser.read_events():
                if event == 'start':
                    stack.append(elem)
                    if namespace is None:
                        match = re.fullmatch(r'\{(http://www.mediawiki.org/xml/export-[0-9.]+/)\}mediawiki',elem.tag)
                        if not match:
                            raise ValueError('unknown MediaWiki XML namespace')
                        namespace = '{'+match[1]+'}'
                    continue
                if elem.tag == namespace+'page':
                    title = elem.findtext(namespace+'title')
                    page_id = elem.findtext(namespace+'id')
                    ns = elem.findtext(namespace+'ns')
                    revisions = elem.findall(namespace+'revision')
                    if not title or not page_id or ns is None or len(revisions)!=1:
                        raise ValueError('current export requires one identifiable revision per page')
                    revision = revisions[0]
                    text_node = revision.find(namespace+'text')
                    if text_node is None:
                        # Slot-aware exports must not silently masquerade as empty text.
                        raise ValueError('unknown MediaWiki revision text schema')
                    text = text_node.text or ''
                    if len(text) > max_page_chars:
                        raise ValueError('page exceeds bounded text size')
                    record = {'title':title, 'page_id':page_id, 'namespace':int(ns),
                              'revision_id':revision.findtext(namespace+'id'),
                              'timestamp':revision.findtext(namespace+'timestamp'),
                              'redirect':(elem.find(namespace+'redirect').get('title')
                                          if elem.find(namespace+'redirect') is not None else None),
                              'text':text,'ordinal':ordinal,
                              'categories':re.findall(r'\[\[(?:Category|分类|分類):([^\]|]+)',text,re.I),
                              'references':[{'raw':m[0], 'char_start':m.start(), 'char_end':m.end()}
                                            for m in re.finditer(r'<ref\b[^>]*(?:/>|>.*?</ref>)',text,re.S|re.I)]}
                    if not record['revision_id']:
                        raise ValueError('missing revision ID')
                    yield record
                    ordinal += 1
                    elem.clear()
                    if len(stack)>1:
                        stack[-2].remove(elem)
                elif len(stack)==2:
                    elem.clear()
                    stack[-2].remove(elem)
                stack.pop()
        parser.close()
    if not ordinal:
        raise ValueError('zero pages in export')


def content(record, *, language):
    text = record['text']
    url = f'https://{language}.wikipedia.org/w/index.php?curid='+record['page_id']
    revision_url = f'https://{language}.wikipedia.org/w/index.php?oldid='+record['revision_id']
    value = {'title':normalize(record['title']), 'text':normalize(text),
             'question':'', 'answer':'', 'options':{}, 'correct_options':[]}
    meta = {'language':language,'canonical_url':url,'revision_url':revision_url,
            'revision_id':record['revision_id'],'revision_timestamp':record['timestamp'],
            'page_id':record['page_id'],'namespace':record['namespace'],
            'categories':record['categories'],'references':record['references'],
            'evidence_class':'encyclopedia_background', 'parser_id':VERSION,
            'content_format':'wikitext_lossless', 'rendered_plaintext':False,
            'source_positions':[{'system':'revision_wikitext_unicode','char_start':0,'char_end':len(text)}],
            'unexpanded_templates':bool('{{' in text),
            'identifiers':[url,revision_url], 'dates':[record['timestamp']],
            'license_declarations':['CC-BY-SA-4.0; third-party exceptions require separate review'],
            'obligations':['revision/history attribution','share-alike adapted text','retain license/change notices'],
            'crop':[], 'region':[], 'growth_stage':[]}
    return value,meta,'document',text


def agricultural_pages(path, cfg, language, counts=None):
    from .quality import QualityRules
    rules = QualityRules(cfg['quality_rules'])
    counts = {} if counts is None else counts
    for record in pages(path):
        counts['scanned_pages'] = counts.get('scanned_pages',0)+1
        if record['namespace']!=0 or record['redirect']:
            reason = 'non_main_or_redirect'
        elif (re.search(r'大学|大學|学院|學院|中学|中學',record['title']) or
              re.search(r'\{\{\s*(?:Infobox[ _](?:person|boxer|athlete|settlement|university|school|military person)|人物|軍人|大学|大學|学校|學校)\b',record['text'],re.I)):
            reason = 'background_entity_or_institution_excluded'
        else:
            value,meta,kind,_ = content(record,language=language)
            # Generic encyclopedia articles often mention a crop once in a
            # bibliography. Require a topical title with body support, or a
            # denser multi-term body; record this as uncalibrated selection.
            topic = re.compile(r'农业|農業|农学|農學|农作|農作|农机|農機|农艺|農藝|农田|農田|栽培|种植|種植|土壤|肥料|灌溉|棉花|小麦|小麥|玉米|水稻|果树|果樹|蔬菜|病虫害|病蟲害|畜牧|养殖|養殖|渔业|漁業|林业|林業|茶树|茶樹|大豆|高粱|葡萄|苹果|蘋果|枣|棗|温室|溫室|\b(?:agricultur\w*|agronom\w*|crop\w*|wheat|maize|cotton|irrigation|soil|fertili\w*|livestock|aquaculture|horticultur\w*|pest\w*|fungicid\w*|cultivar\w*)\b',re.I)
            hits = rules.zh.findall(record['text']) + rules.en.findall(record['text'])
            topical = bool(topic.search(record['title'])) and bool(topic.search(record['text']))
            dense = len(set(hits))>=3 and len(hits)>=8 and len(hits)/max(1,len(record['text']))>=0.001
            decision = rules.judge(value,meta,kind)
            plausible = decision['status']=='agri_candidate' or (
                decision['status']=='needs_review' and decision['rule_signals']['high_risk'])
            reason = 'domain_candidates' if plausible and (topical or dense) else 'domain_or_quality_excluded'
        counts[reason] = counts.get(reason,0)+1
        if reason=='domain_candidates':
            yield record


def sql_rows(path: Path, table: str):
    """Read dump CREATE columns and extended/multiline INSERTs; never execute SQL.

    String escaping is interpreted only inside SQL string literals. Unknown
    CREATE/INSERT layouts fail, rather than guessing a categorylinks column.
    """
    if not re.fullmatch(r'[a-z_]+',table):
        raise ValueError('unsafe table name')
    opener = gzip.open if path.name.endswith('.gz') else open
    columns, create, inserting, count = [], False, False, 0
    inside, quoted, escaped, fields, current = False, False, False, [], []
    escapes = {'n':'\n','r':'\r','t':'\t','0':'\0','Z':'\x1a'}
    with opener(path,'rt',encoding='utf-8',errors='strict') as f:
        for line in f:
            if line.startswith('CREATE TABLE `'+table+'`'):
                create=True
                continue
            if create:
                m=re.match(r'\s*`([^`]+)`\s+',line)
                if m:
                    columns.append(m[1])
                if line.lstrip().startswith(')'):
                    create=False
                continue
            if not inserting:
                if not line.startswith('INSERT INTO `'+table+'`'):
                    continue
                m=re.match(r'INSERT INTO `'+table+r'`(?:\s*\(([^)]*)\))?\s+VALUES\s*',line)
                if not m or not columns:
                    raise ValueError('unknown SQL schema/INSERT')
                selected = re.findall(r'`([^`]+)`',m[1]) if m[1] else columns
                if not selected or not set(selected)<=set(columns):
                    raise ValueError('unknown explicit INSERT columns')
                inserting=True
                line=line[m.end():]
            for ch in line:
                if quoted:
                    if escaped:
                        current.append(escapes.get(ch,ch));escaped=False
                    elif ch=='\\':
                        escaped=True
                    elif ch=="'":
                        quoted=False
                    else:
                        current.append(ch)
                elif ch=="'":
                    quoted=True
                elif ch=='(':
                    if inside:
                        raise ValueError('nested SQL expressions forbidden')
                    inside=True;fields=[];current=[]
                elif ch in ',)' and inside:
                    fields.append(''.join(current));current=[]
                    if ch==')':
                        if len(fields)!=len(selected):
                            raise ValueError('SQL column count mismatch')
                        yield dict(zip(selected,fields))
                        count+=1;inside=False
                elif ch==';' and not inside:
                    inserting=False
                elif inside:
                    current.append(ch)
                elif not ch.isspace() and ch!=',':
                    raise ValueError('unknown SQL outside tuple')
    if quoted or inside or inserting:
        raise ValueError('truncated INSERT')
    if not count:
        raise ValueError('zero SQL rows')
