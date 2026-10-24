"""JATS body/abstract extraction with tables and source node locations."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from .contract import normalize

XLINK = '{http://www.w3.org/1999/xlink}href'
VERSION = 'jats-body-table-v1'


def read(path: Path):
    if path.stat().st_size > 32*1024*1024:
        raise ValueError('JATS input exceeds per-article limit')
    original = path.read_text(encoding='utf-8-sig')
    if re.search(r'<!\s*ENTITY|<!DOCTYPE[^>]*\[',original,re.I):
        raise ValueError('JATS entity/internal DTD forbidden')
    root = ET.fromstring(original)
    if root.tag!='article':
        raise ValueError('unknown JATS root/namespace')
    ids = {n.get('pub-id-type'):''.join(n.itertext()).strip() for n in root.findall('.//article-id')}
    if not (ids.get('pmc') or ids.get('pmcid') or ids.get('doi')):
        raise ValueError('JATS missing stable article identity')
    return {'original_xml':original, 'ids':ids}


def content(record):
    original=record['original_xml']; root=ET.fromstring(original);ids=record['ids']
    title=normalize(''.join(root.find('.//article-title').itertext())) if root.find('.//article-title') is not None else ''
    texts, positions, tables = [], [], []
    length=0
    def add(text,xpath,kind):
        nonlocal length
        text=normalize(text)
        if not text:
            return
        if texts:
            length+=2
        start=length;texts.append(text);length+=len(text)
        positions.append({'xpath':xpath,'kind':kind,'char_start':start,'char_end':length,
                          'source_position_system':'JATS_xpath_with_text_view_offsets'})
    def walk(node,xpath):
        if node.tag=='table-wrap':
            rows=[[normalize(''.join(cell.itertext())) for cell in row if cell.tag in ('td','th')]
                  for row in node.findall('.//tr')]
            caption=normalize(''.join(node.find('caption').itertext())) if node.find('caption') is not None else ''
            footnotes=[normalize(''.join(n.itertext())) for n in node.findall('.//table-wrap-foot')]
            tables.append({'xpath':xpath,'rows':rows,'caption':caption,'footnotes':footnotes,
                           'original_xml':ET.tostring(node,encoding='unicode')})
            add('\n'.join([caption]+[' | '.join(row) for row in rows]+footnotes),xpath,'table')
            return
        if node.tag in ('p','title'):
            add(''.join(node.itertext()),xpath,node.tag)
            return
        counts={}
        for child in node:
            counts[child.tag]=counts.get(child.tag,0)+1
            walk(child,f'{xpath}/{child.tag}[{counts[child.tag]}]')
    add(title,'/article/front/article-meta/title-group/article-title','title')
    abstract=root.find('.//article-meta/abstract')
    if abstract is not None:
        walk(abstract,'/article/front/article-meta/abstract')
    body=root.find('body')
    if body is None:
        raise ValueError('JATS has no full body; not a fulltext document')
    walk(body,'/article/body')
    text='\n\n'.join(texts)
    licenses=[{'href':n.get(XLINK),'text':normalize(''.join(n.itertext()))}
              for n in root.findall('.//permissions/license')]
    meta={'language':root.get('{http://www.w3.org/XML/1998/namespace}lang','en'),
          'identifiers':[('https://doi.org/'+ids['doi'])] if ids.get('doi') else list(ids.values()),
          'doi':ids.get('doi'),'pmcid':ids.get('pmc') or ids.get('pmcid'),
          'evidence_class':'research_fulltext','article_type':root.get('article-type'),
          'license_declarations':licenses,'source_positions':positions,'tables':tables,
          'parser_id':VERSION,'crop':[],'region':[],'growth_stage':[],
          'factual_accuracy':'not_measured','third_party_material_review':'pending'}
    return {'title':title,'text':text,'question':'','answer':'','options':{},'correct_options':[]},meta,'document',original
