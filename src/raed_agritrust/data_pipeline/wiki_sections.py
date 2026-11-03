"""Exact heading policy for prose selection; titles are not language guesses."""
import re
import unicodedata

from .contract import text_hash

VERSION = 'wiki-nonprose-section-policy-v1'
NON_PROSE_TITLES = frozenset('''references|bibliography|external links|see also|notes|further reading|sources|works cited|publications|selected publications|selected works|参考文献|參考文獻|参考资料|參考資料|外部链接|外部連結|外部連接|参见|參見|注释|註釋|注釋|注解|注釈|延伸阅读|延伸閱讀|参考|參考|参考来源|參考來源|书目|書目|参考书目|參考書目|著作与论文|著作與論文|著作及论文|著作及論文|进一步阅读|進一步閱讀'''.split('|'))


def non_prose_title(title):
    # Exact names only: a chapter about reference evapotranspiration is prose.
    return ' '.join(unicodedata.normalize('NFC', title).casefold().split()) in NON_PROSE_TITLES


def section_intervals(parsed, source_text):
    """Use real Heading nodes; literal '#' text cannot change section context."""
    text = parsed['text']
    if text_hash(source_text) != parsed['source_text_sha256'] or text_hash(text) != parsed['text_sha256']:
        raise ValueError('Wiki section text hash mismatch')
    cursor = source_cursor = 0
    headings = []
    for segment in parsed['segments']:
        a, b = segment['source_start'], segment['source_end']
        if type(a) is not int or type(b) is not int or a != source_cursor or not a < b <= len(source_text) or text_hash(source_text[a:b]) != segment['source_sha256']:
            raise ValueError('Wiki source node coverage/hash mismatch')
        value = segment['text']
        if text[cursor:cursor+len(value)] != value:
            raise ValueError('Wiki parsed node text mismatch')
        candidates = list(re.finditer(r'(?m)^(#{1,6})[ \t]+([^\n]+?)[ \t]*$', value))
        if candidates and segment['node_kind'] != 'Text':
            # Headings can be nested inside a top-level HTML container. Verify
            # actual syntax nodes before treating a rendered '#' line as one.
            import mwparserfromhell as mw
            from .wiki_plaintext import parse
            if mw.__version__ != '0.7.2':
                raise ValueError('pinned Wiki parser required for nested headings')
            source_headings = mw.parse(source_text[a:b]).filter_headings(recursive=True)
            available = [(h.level,parse(str(h.title))['text'].strip(),text_hash(str(h))) for h in source_headings]
            previous_heading = -1
            for match in candidates:
                title = match[2].strip(); level = len(match[1])
                # A standalone title reparse numbers its own references from 1;
                # the frozen full page numbers them globally. Preserve the
                # actual rendered title and compare only this parser counter.
                canonical_title=lambda t: re.sub(r'\[参考[0-9]+\]','[参考#]',t)
                found = [i for i,h in enumerate(available) if i>previous_heading and h[0] == level and canonical_title(h[1]) == canonical_title(title)]
                if not found:
                    # A literal numbered-list line is not a source Heading.
                    continue
                previous_heading = found[0]
                headings.append(dict(level=level,title=title,start=cursor+match.start(1),end=cursor+match.end(),
                                     source_span=[a,b],source_sha256=segment['source_sha256'],issues=segment['issues'],
                                     source_position_scope='enclosing_top_level_syntax_node',
                                     heading_raw_sha256=available[previous_heading][2]))
        source_cursor = b
        cursor += len(value)
    if source_cursor != len(source_text) or cursor != len(text):
        raise ValueError('Wiki node coverage incomplete')
    intervals, stack = [], []
    previous = 0
    for heading in headings:
        if previous < heading['start']:
            intervals.append(dict(start=previous, end=heading['start'], headings=list(stack), section_path=[h['title'] for h in stack]))
        stack = [h for h in stack if h['level'] < heading['level']] + [heading]
        previous = heading['start']
    if previous < len(text):
        intervals.append(dict(start=previous, end=len(text), headings=list(stack), section_path=[h['title'] for h in stack]))
    return intervals


def non_prose_overlaps(chunk, intervals):
    a, b = chunk['char_start'], chunk['char_end']
    return [dict(parent_span=[max(a,s['start']), min(b,s['end'])], section_path=s['section_path'],
                 headings=s['headings'], blocked_titles=[h['title'] for h in s['headings'] if non_prose_title(h['title'])])
            for s in intervals if a < s['end'] and b > s['start'] and any(non_prose_title(h['title']) for h in s['headings'])]
