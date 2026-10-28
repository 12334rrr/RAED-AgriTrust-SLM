"""Offline structured Wikipedia parsing; source syntax is never executed.

Optional pinned mwparserfromhell 0.7.2 runtime. Unknown templates, formulae,
tables and media stay explicit, with source spans. This is not MediaWiki/Lua
expansion and does not grant knowledge-index or training permission.
"""
from collections import Counter
import re

from .contract import text_hash

VERSION='wiki-structured-plaintext-v2'


def parse(text):
    import mwparserfromhell as mw
    from mwparserfromhell import nodes as N
    if mw.__version__!='0.7.2':raise ValueError('pinned mwparserfromhell 0.7.2 required')
    code=mw.parse(text)
    if str(code)!=text:raise ValueError('wikitext parser roundtrip mismatch')
    refs=[];templates=[];tables=[];media=[];segments=[];stats=Counter()

    def render_code(value,span,depth):
        if depth>100:raise ValueError('bounded wiki render depth exceeded')
        pieces=[];flags=set()
        for node in value.nodes:
            piece,issues=render(node,span,depth+1);pieces.append(piece);flags.update(issues)
        return ''.join(pieces),flags

    def table(node,span,depth):
        rows=[];issues={'table_requires_structural_review'}
        for tr in node.contents.filter_tags(recursive=False) if node.contents is not None else []:
            if str(tr.tag).strip().lower()!='tr':continue
            cells=[]
            for cell in tr.contents.filter_tags(recursive=False):
                kind=str(cell.tag).strip().lower()
                if kind not in ('th','td'):continue
                value,flags=render_code(cell.contents,span,depth+1);issues.update(flags)
                cells.append(dict(kind=kind,text=value,attributes={str(a.name):str(a.value or '')for a in cell.attributes}))
            if cells:rows.append(cells)
        tables.append(dict(enclosing_source_span=list(span),raw_sha256=text_hash(str(node)),rows=rows,
                           complete_cell_structure=bool(rows),issues=sorted(issues)))
        return '\n\n[结构化表格 '+str(len(tables))+'，见表格字段]\n\n',issues

    def render(node,span,depth):
        stats[type(node).__name__]+=1
        if isinstance(node,N.Text):return str(node),set()
        if isinstance(node,N.Comment):return '',set()
        if isinstance(node,N.HTMLEntity):return node.normalize(),set()
        if isinstance(node,N.Heading):
            value,flags=render_code(node.title,span,depth)
            return '\n\n'+('#'*node.level)+' '+value.strip()+'\n\n',flags
        if isinstance(node,N.Template):
            templates.append(dict(name=str(node.name).strip(),enclosing_source_span=list(span),raw_sha256=text_hash(str(node)),
                                  parameters=[dict(name=str(p.name),value=str(p.value))for p in node.params]))
            return '[未展开模板：'+str(node.name).strip()+']',{'unexpanded_template'}
        if isinstance(node,N.Argument):return '[未展开模板参数]',{'unexpanded_argument'}
        if isinstance(node,N.Wikilink):
            title=str(node.title).strip()
            if re.match(r'^(?:File|Image|Category|文件|檔案|图像|圖像|分类|分類):',title,re.I):
                media.append(dict(target=title,enclosing_source_span=list(span),caption=str(node.text or '')))
                return '',{'media_or_category_omitted'}
            return render_code(node.text if node.text is not None else node.title,span,depth)
        if isinstance(node,N.ExternalLink):
            value,flags=render_code(node.title,span,depth)if node.title is not None else(str(node.url),set())
            return value,flags
        if isinstance(node,N.Tag):
            name=str(node.tag).strip().lower()
            if name=='ref':
                refs.append(dict(enclosing_source_span=list(span),raw=str(node),name=next((str(a.value)for a in node.attributes if str(a.name)=='name'),None)))
                return '[参考'+str(len(refs))+']',set()
            if name in ('references','templatestyles'):return '',set()
            if name=='table':return table(node,span,depth)
            if name in ('script','style','iframe','object','embed'):
                return '[已隔离主动内容]',{'active_content_quarantined'}
            if name in ('math','chem','score','timeline','graph','mapframe'):
                return '[未渲染结构：'+name+']',{'unrendered_structure'}
            if name in ('br','hr'):return '\n',set()
            value,flags=render_code(node.contents,span,depth)if node.contents is not None else('',set())
            if name in ('sup','sub'):
                # Retain the distinction rather than conflating m² with m2.
                return '{'+name+':'+value+'}',flags|{'explicit_superscript_or_subscript'}
            if name in ('blockquote','q'):flags.add('third_party_quotation')
            if name in ('p','div','section','li','ul','ol','tr'):value='\n'+value+'\n'
            if name not in ('b','i','strong','em','span','small','big','u','s','del','ins','font','center','p','div','section','li','ul','ol','tr','td','th','nowiki','pre','code','blockquote','q','sup','sub'):
                flags.add('unrecognized_html_tag')
            return value,flags
        return '[未解析节点：'+type(node).__name__+']',{'unknown_node'}

    offset=0
    for node in code.nodes:
        end=offset+len(str(node));value,flags=render(node,(offset,end),0)
        segments.append(dict(source_start=offset,source_end=end,node_kind=type(node).__name__,
                             text=value,issues=sorted(flags),source_sha256=text_hash(text[offset:end])))
        offset=end
    if offset!=len(text):raise ValueError('source node coverage incomplete')
    plaintext=''.join(r['text']for r in segments)
    return dict(parser_version=VERSION,parser_dependency='mwparserfromhell==0.7.2',
                coordinate_system='normalized_parent_wikitext_unicode_characters',
                structured_span_scope='enclosing_top_level_syntax_node; nested item hash describes the item, not its enclosing span',
                source_text_sha256=text_hash(text),source_chars=len(text),source_node_coverage=1.0,
                text=plaintext,text_sha256=text_hash(plaintext),segments=segments,
                references=refs,templates=templates,tables=tables,media=media,node_counts=dict(stats),
                unresolved_template_count=len(templates),all_templates_expanded=not templates,
                render_scope='Offline node extraction with explicit unresolved structures; no Lua/template execution or complete MediaWiki rendering.',
                index_permission='unchanged_not_granted_by_parsing')
