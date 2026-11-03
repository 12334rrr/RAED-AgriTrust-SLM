"""Field-bound language evidence; no script-to-language guessing or corpus rewrite."""
from collections import Counter
import re
import unicodedata
from .data_pipeline.contract import normalize, text_hash
from .data_pipeline.quality import LANG_CODES
from .field_layer import detect_script

VERSION='field-bound-language-review-v4'
PATTERNS={'latin':r'[A-Za-zÀ-ÿ]','cjk':r'[\u3400-\u4dbf\u4e00-\u9fff]',
          'cyrillic':r'[\u0400-\u04ff]','arabic':r'[\u0600-\u06ff]',
          'kana':r'[\u3040-\u30ff]','hangul':r'[\uac00-\ud7af]'}


def script_counts(text):
    return {name:len(re.findall(pattern,text)) for name,pattern in PATTERNS.items()}


def source_code(code):
    code=(code or '').lower().replace('_','-')
    return LANG_CODES.get(code,code) or None


def agris_ranges(parent):
    md=parent['metadata'];fields=[]
    titles=md.get('titles',[])
    if titles and titles[0].get('text'):
        fields.append(dict(field='title',ordinal=0,text=normalize(titles[0]['text']),source_language_tag=titles[0].get('lang')))
    fields.extend(dict(field='abstract',ordinal=i,text=normalize(a['text']),source_language_tag=a.get('lang')) for i,a in enumerate(md.get('abstracts',[])))
    if '\n\n'.join(f['text'] for f in fields)!=parent['content']['text']:
        raise ValueError('field/parent text mapping differs; no substring inference')
    cursor=0
    for field in fields:
        field.update(start=cursor,end=cursor+len(field['text']))
        cursor=field['end']+2
    return fields


def reconcile(parent,chunk):
    body=parent['content']['text'];a,b=chunk['char_start'],chunk['char_end']
    if not (0<=a<b<=len(body)) or body[a:b]!=chunk['text'] or text_hash(body)!=chunk['doc_version']:
        raise ValueError('frozen chunk/parent mismatch')
    if parent.get('upstream_locator',{}).get('type')=='wiki_parsed_prose':
        result=reconcile_wiki(parent,chunk)
        if result is not None:return result
    if parent.get('upstream_locator',{}).get('type')!='agris':
        return dict(schema_version=VERSION,chunk_id=chunk['chunk_id'],status='non_agris_field_mapping_pending',segments=[],resolved_language=None,
                    reasons=['wiki_or_other_language_scope_pending','bibliographic_or_quotation_review_pending'])
    segments=[]
    for field in agris_ranges(parent):
        start,end=max(a,field['start']),min(b,field['end'])
        if start>=end:continue
        text=body[start:end];counts=script_counts(text);tag=source_code(field['source_language_tag'])
        # Keep metadata assertion distinct from a measured language gold.
        expected={'en':'latin','zh':'cjk','ru':'cyrillic','ar':'arabic','sr':'cyrillic','srp':'cyrillic'}.get(tag)
        conflicts=[]
        if expected:
            if counts[expected]<8:conflicts.append('short_or_script_incompatible_with_source_tag')
            if tag=='en' and sum(v for k,v in counts.items() if k!='latin')>=8:conflicts.append('other_script_inside_english_field')
            if tag=='zh' and (counts['kana']>=3 or counts['hangul']>=3):conflicts.append('non_chinese_east_asian_script')
        resolved=tag if tag and expected and not conflicts else None
        segments.append(dict(field=field['field'],ordinal=field['ordinal'],parent_span=[start,end],chunk_span=[start-a,end-a],
                             coordinate_system='original_unicode_characters',text_sha256=text_hash(text),source_language_tag=field['source_language_tag'],
                             language_from_compatible_source_tag=resolved,script_counts=counts,coarse_script=detect_script(text),
                             review_reasons=conflicts+([] if tag else ['missing_source_language_tag']),
                             vocabulary_scope='en_zh_only' if resolved in ('en','zh') else 'pending_or_unsupported',
                             basis='frozen_field_metadata_and_exact_range_not_expert_language_gold'))
    resolved={s['language_from_compatible_source_tag'] for s in segments if s['language_from_compatible_source_tag']}
    unresolved=any(s['language_from_compatible_source_tag'] is None for s in segments)
    readable=sum(s['chunk_span'][1]-s['chunk_span'][0] for s in segments if s['language_from_compatible_source_tag'] in ('en','zh'))
    # A multilingual title does not erase a separately tagged readable abstract.
    status='field_languages_recorded' if not unresolved else 'partial_field_scope_pending'
    mixed=len({max(s['script_counts'],key=s['script_counts'].get) for s in segments if any(s['script_counts'].values())})>1
    return dict(schema_version=VERSION,chunk_id=chunk['chunk_id'],status=status,segments=segments,
                resolved_language=next(iter(resolved)) if len(resolved)==1 and not unresolved else None,
                readable_tagged_chars=readable,mixed_field_scripts=mixed,
                reasons=['chunk_label_requires_field_scope'] if mixed else [],
                language_gold_verified=False,formal_R1=False)


WIKI_MARKER=re.compile(r'\[未展开(?:模板|结构)[:：][^\]\n]*\]|\[参考\d+\]')


def mask_wiki_markers(text):
    spans=[dict(start=m.start(),end=m.end(),surface=m.group(),coordinate_system='original_unicode_characters') for m in WIKI_MARKER.finditer(text)]
    return WIKI_MARKER.sub(lambda m:' '*len(m.group()),text),spans


def reconcile_wiki(parent,chunk):
    md=parent['metadata'];loc=parent['upstream_locator'];lang=md.get('language')
    original=md.get('wiki_derivation',{}).get('original_parent_ref',{})
    if lang not in ('en','zh') or original.get('language')!=lang or '/'+lang+'wiki/' not in loc.get('path','') or not md.get('canonical_url','').startswith('https://'+lang+'.wikipedia.org/'):
        return None
    clean,spans=mask_wiki_markers(chunk['text']);script=detect_script(clean);counts=script_counts(clean)
    expected='latin' if lang=='en' else 'cjk'
    compatible=script==expected
    enough=counts[expected]>=20
    resolved=lang if compatible and enough else None
    if lang=='en' and not resolved and enough:
        return reconcile_wiki_partial(parent,chunk,clean,spans,script,counts)
    return dict(schema_version=VERSION,chunk_id=chunk['chunk_id'],status='wiki_parser_marker_reconciled' if resolved else 'wiki_content_language_review_pending',
                resolved_language=resolved,source_language=lang,segments=[],ignored_parser_markers=spans,cleaned_coarse_script=script,
                cleaned_script_counts=counts,cleaned_text_sha256=text_hash(clean),readable_tagged_chars=sum(counts.values()) if resolved else 0,
                mixed_field_scripts=False,language_gold_verified=False,formal_R1=False,
                reasons=['synthetic_chinese_parser_markers_excluded_from_language_detection'] if spans else [],
                quality_reasons=['empty_after_parser_marker_mask'] if not clean.strip() else [],
                basis='frozen_wiki_edition_metadata_and_parser_markers; not raw_dump_reparse_or_expert_language_gold')


def reconcile_wiki_partial(parent,chunk,clean,markers,script,counts):
    """Edition-tagged Latin scopes; embedded names stay original and unresolved."""
    a,b=chunk['char_start'],chunk['char_end'];body=parent['content']['text']
    working,_=mask_wiki_markers(body)
    if working[a:b]!=clean:raise ValueError('Wiki chunk boundary truncates a parser marker')
    excluded=[]
    for token in re.finditer(r'\S+',working):
        if not any(unicodedata.category(c).startswith('L') and 'LATIN' not in unicodedata.name(c,'') for c in token.group()):continue
        lo,hi=max(a,token.start()),min(b,token.end())
        if lo<hi:excluded.append((lo-a,hi-a))
    segments=[];cursor=0
    for lo,hi in excluded+[(len(clean),len(clean))]:
        if cursor<lo:
            value=clean[cursor:lo]
            if script_counts(value)['latin']>=8:
                segments.append(dict(field='wiki_edition_tagged_latin_scope',ordinal=len(segments),parent_span=[a+cursor,a+lo],chunk_span=[cursor,lo],
                                     coordinate_system='original_unicode_characters',text_sha256=text_hash(chunk['text'][cursor:lo]),
                                     source_language_tag='en',language_from_compatible_source_tag='en',review_reasons=[],
                                     parser_markers_masked=True,working_text_sha256=text_hash(value),
                                     basis='bound_edition_metadata_not_expert_language_gold'))
        cursor=hi
    return dict(schema_version=VERSION,chunk_id=chunk['chunk_id'],status='wiki_partial_body_scope_recorded',resolved_language=None,source_language='en',
                segments=segments,ignored_parser_markers=markers,cleaned_coarse_script=script,cleaned_script_counts=counts,
                cleaned_text_sha256=text_hash(clean),readable_tagged_chars=sum(s['chunk_span'][1]-s['chunk_span'][0] for s in segments),
                excluded_non_latin_tokens=[dict(chunk_span=[lo,hi],parent_span=[a+lo,a+hi],surface=chunk['text'][lo:hi],reason='embedded_token_language_pending') for lo,hi in excluded],
                mixed_field_scripts=True,language_gold_verified=False,formal_R1=False,reasons=['embedded_non_latin_names_or_quotes_require_review'],
                basis='frozen_wiki_edition_metadata_and_exact_parsed_ranges; not raw_dump_reparse_or_expert_language_gold')
