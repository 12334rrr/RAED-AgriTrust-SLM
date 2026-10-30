"""Paragraph scope diagnostics over frozen parsed Wiki text; no rights grant.

Inline nodes stay together. Empty-output nodes still taint their surrounding
paragraph, so dropping a media/unknown node never silently joins approved prose.
"""
import re
from urllib.parse import parse_qs, urlsplit

from .contract import digest, text_hash

VERSION = 'wiki-paragraph-scope-inventory-v3'
BREAK = re.compile(r'\n[ \t]*\n+')
QUOTE = re.compile('["“”‘’「」『』«»]')
ASCII_QUOTE_START = re.compile(r"(?<![\w'])'")
RESIDUAL_MARKUP = re.compile(r'-\{|\}-|\{\{|\}\}|\[\[|\]\]|<\s*/?\s*[A-Za-z][^>]*>')
RAW_QUOTE_CONTEXT = re.compile(r'<\s*/?\s*(?:blockquote|q)(?:\s|>|/)', re.I)
NOTICE = re.compile(r'copyvio|copyright|attribution|copied|public domain|^pd[- _]|^cc[- _]|^gfdl|^引用|^版權|^版权|^抄袭', re.I)


def attribution_codes(row):
    result = []
    a = row.get('source_attribution', {})
    language = row.get('language')
    for key, parameter, identity in [('canonical_url', 'curid', 'page_id'), ('revision_url', 'oldid', 'revision_id')]:
        value = a.get(key)
        if not isinstance(value, str):
            result.append('missing_' + key)
            continue
        u = urlsplit(value)
        if (language not in ('en', 'zh') or u.scheme != 'https' or u.netloc != language+'.wikipedia.org'
                or u.path != '/w/index.php' or u.fragment or u.username or u.password
                or not re.fullmatch('[0-9]+', str(a.get(identity, '')))
                or parse_qs(u.query) != {parameter: [str(a[identity])]}):
            result.append('unbound_' + key)
    return result


def paragraphs(row, min_chars=20):
    if type(min_chars) is not int or min_chars < 20:
        raise ValueError('scope inventory cannot lower the 20-character floor')
    original = row['source_text']; parsed = row['parsed']; text = parsed['text']
    if text_hash(original) != row['parent_doc_version'] or text_hash(text) != parsed['text_sha256']:
        raise ValueError('Wiki source/parsed hash mismatch')
    nodes=[];source_cursor=parsed_cursor=0;pieces=[]
    for segment in parsed['segments']:
        a,b=segment['source_start'],segment['source_end']
        if (type(a)is not int or type(b)is not int or a!=source_cursor or not a<b<=len(original)
                or text_hash(original[a:b])!=segment['source_sha256']):
            raise ValueError('Wiki source node gap, overlap or drift')
        value=segment['text'];end=parsed_cursor+len(value)
        nodes.append(dict(parsed_start=parsed_cursor,parsed_end=end,**segment))
        source_cursor=b;parsed_cursor=end;pieces.append(value)
    if source_cursor!=len(original)or ''.join(pieces)!=text:
        raise ValueError('Wiki source/parsed node coverage mismatch')
    page_codes=attribution_codes(row)
    if RAW_QUOTE_CONTEXT.search(text):
        page_codes.append('unresolved_html_quotation_context_requires_review')
    if any(NOTICE.search(item['name'])for item in parsed.get('templates', [])):
        page_codes.append('page_attribution_or_copyright_notice_requires_review')
    original_quality=row.get('original_quality', {})
    parent_candidate=(original_quality.get('terminal_state')=='content_candidate'
                      and original_quality.get('rule_signals',{}).get('high_risk')is False)
    starts=0;bounds=[]
    for match in BREAK.finditer(text):bounds.append((starts,match.end()));starts=match.end()
    if starts<len(text):bounds.append((starts,len(text)))
    node_cursor=0
    for a,b in bounds:
        value=text[a:b]
        if not value.strip():continue
        while node_cursor<len(nodes)and nodes[node_cursor]['parsed_end']<a:node_cursor+=1
        involved=[];cursor=node_cursor
        while cursor<len(nodes)and nodes[cursor]['parsed_start']<=b:
            n=nodes[cursor]
            if ((a<n['parsed_end']and b>n['parsed_start'])
                    or (n['parsed_start']==n['parsed_end']and a<=n['parsed_start']<=b)):involved.append(n)
            cursor+=1
        codes=set(page_codes)
        for node in involved:codes.update('parser_issue:'+flag for flag in node['issues'])
        if len(value.strip())<min_chars:codes.add('too_short')
        if re.match(r'^\s*#{1,6}\s',value):codes.add('heading_not_standalone_prose')
        if QUOTE.search(value)or ASCII_QUOTE_START.search(value):codes.add('literal_quotation_requires_scope_review')
        if RESIDUAL_MARKUP.search(value):codes.add('residual_wiki_markup_requires_review')
        sha=text_hash(value)
        yield dict(paragraph_id=digest([row['record_id'],VERSION,a,b,sha]),record_id=row['record_id'],
            start=a,end=b,text_sha256=sha,chars=b-a,shape_candidate=not codes,
            parent_quality_candidate=parent_candidate,scope_codes=sorted(codes),
            index_permission_unchanged=row.get('rights',{}).get('purposes',{}).get('index',{}).get('eligible')is True,
            source_nodes=[{k:n[k]for k in ('source_start','source_end','source_sha256','node_kind','issues')}for n in involved],
            scope='Paragraph inventory only. No license/quality approval, no new knowledge chunk or training grant.')
