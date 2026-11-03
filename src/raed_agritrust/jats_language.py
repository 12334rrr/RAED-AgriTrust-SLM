"""Replay JATS extraction before assigning language to exact, bounded text scopes.

An article language declaration does not translate embedded names or quotations.
Tokens with non-Latin letters remain unresolved; no scientific symbol is renamed.
Coordinates refer to the frozen parsed text, never XML bytes or NFKC text.
"""
import re
import unicodedata
import xml.etree.ElementTree as ET

from .data_pipeline import jats
from .data_pipeline.contract import text_hash
from .language_reconciliation import script_counts, source_code
from .field_layer import detect_script

VERSION = 'jats-node-language-scope-v1'
XML_LANG = '{http://www.w3.org/XML/1998/namespace}lang'


def source_node(root, xpath):
    """Resolve the extractor's absolute paths without silently picking a sibling."""
    if not isinstance(xpath, str) or not re.fullmatch(r'/article(?:/[A-Za-z][\w.-]*(?:\[[1-9][0-9]*\])?)*', xpath):
        raise ValueError('unsupported JATS source xpath')
    node = root
    language, language_path = root.get(XML_LANG), '/article' if XML_LANG in root.attrib else None
    path = '/article'
    for part in xpath.split('/')[2:]:
        match = re.fullmatch(r'([^\[]+)(?:\[([0-9]+)\])?', part)
        tag, ordinal = match.groups()
        children = [child for child in node if child.tag == tag]
        if ordinal is None:
            if len(children) != 1:
                raise ValueError('ambiguous or missing JATS source node')
            node = children[0]
        else:
            index = int(ordinal) - 1
            if index >= len(children):
                raise ValueError('missing JATS source node')
            node = children[index]
        path += '/' + part
        if XML_LANG in node.attrib:
            language, language_path = node.get(XML_LANG), path
    return node, language, language_path


def has_non_latin_letter(text):
    return any(unicodedata.category(c).startswith('L') and 'LATIN' not in unicodedata.name(c, '') for c in text)


def reconcile_jats(parent, chunk, record):
    content, metadata, kind, original = jats.content(record)
    body = parent['content']['text']
    a, b = chunk['char_start'], chunk['char_end']
    if not (type(a) is int and type(b) is int and 0 <= a < b <= len(body)) or body[a:b] != chunk['text'] or text_hash(body) != chunk['doc_version']:
        raise ValueError('frozen chunk/parent mismatch')
    if parent['upstream_locator']['type'] != 'jats_xml' or parent['record_type'] != kind:
        raise ValueError('not a JATS document')
    if parent['original_text_hash'] != text_hash(original) or parent['content'] != content:
        raise ValueError('raw JATS replay differs from frozen parent')
    for key in ('parser_id', 'language', 'source_positions'):
        if parent['metadata'].get(key) != metadata[key]:
            raise ValueError('raw JATS metadata replay differs: ' + key)
    root = ET.fromstring(original)
    segments, exclusions = [], []
    for position in metadata['source_positions']:
        lo, hi = max(a, position['char_start']), min(b, position['char_end'])
        if lo >= hi:
            continue
        xpath = position['xpath']
        node, raw_tag, language_path = source_node(root, xpath)
        tag = source_code(raw_tag)
        # Inline language changes cannot be mapped by a whole-node assertion.
        nested_change = any(XML_LANG in n.attrib and source_code(n.get(XML_LANG)) != tag for n in node.iter() if n is not node)
        reason = None
        if nested_change:
            reason = 'nested_xml_language_change_requires_finer_mapping'
        elif tag != 'en':
            reason = 'missing_or_unsupported_explicit_xml_language'
        elif position['kind'] == 'table':
            reason = 'table_cell_language_mapping_pending'
        excluded = []
        if reason is None:
            # Compute on the complete node, so a chunk boundary cannot truncate
            # a mixed-script token and turn its Latin suffix into English.
            node_text = body[position['char_start']:position['char_end']]
            for token in re.finditer(r'\S+', node_text):
                if not has_non_latin_letter(token.group()):
                    continue
                start = max(lo, position['char_start'] + token.start())
                end = min(hi, position['char_start'] + token.end())
                if start < end:
                    excluded.append((start, end))
                    exclusions.append(dict(parent_span=[start, end], chunk_span=[start-a, end-a],
                                           surface=body[start:end], text_sha256=text_hash(body[start:end]), xpath=xpath,
                                           reason='non_latin_token_not_language_gold_or_parser_noise'))
        boundaries = []
        cursor = lo
        for start, end in excluded:
            if cursor < start:
                boundaries.append((cursor, start, None))
            boundaries.append((start, end, 'non_latin_token_requires_review'))
            cursor = end
        if cursor < hi:
            boundaries.append((cursor, hi, reason))
        for start, end, pending in boundaries:
            text = body[start:end]
            if not text.strip():
                continue
            counts = script_counts(text)
            if pending is None and counts['latin'] < 8:
                pending = 'short_scope_not_language_gold'
            segments.append(dict(field='jats_' + position['kind'], ordinal=len(segments), xpath=xpath,
                                 node_parent_span=[position['char_start'], position['char_end']],
                                 parent_span=[start, end], chunk_span=[start-a, end-a],
                                 coordinate_system='original_unicode_characters', text_sha256=text_hash(text),
                                 source_language_tag=raw_tag, source_language_xpath=language_path,
                                 language_from_compatible_source_tag='en' if pending is None else None,
                                 script_counts=counts, coarse_script=detect_script(text),
                                 review_reasons=[pending] if pending else [],
                                 vocabulary_scope='en_zh_only' if pending is None else 'pending_or_unsupported',
                                 basis='raw_xml_replay_and_explicit_inherited_tag_not_expert_language_gold'))
    readable = sum(s['chunk_span'][1]-s['chunk_span'][0] for s in segments if s['language_from_compatible_source_tag'] == 'en')
    pending = any(s['language_from_compatible_source_tag'] is None for s in segments)
    return dict(schema_version=VERSION, chunk_id=chunk['chunk_id'], segments=segments,
                status='jats_partial_field_scope_recorded' if pending else 'jats_field_scopes_recorded',
                resolved_language='en' if readable and not pending else None,
                readable_tagged_chars=readable, excluded_non_latin_tokens=exclusions,
                raw_reparse_verified=True, language_gold_verified=False, formal_R1=False,
                mixed_field_scripts=bool(exclusions), reasons=['source_declaration_is_not_expert_language_gold'])
