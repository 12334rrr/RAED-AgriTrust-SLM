"""Scoped lexicon mentions with both normalized and exact original coordinates."""
from bisect import bisect_left,bisect_right
import unicodedata
import re
from . import field_layer
from .data_pipeline.contract import text_hash
from .language_reconciliation import mask_wiki_markers

VERSION='scoped-context-mentions-v2'
FIELDS=('crop','region','growth_stage','applicable_conditions')


def original_span(original,working,start,end):
    """Fail closed when a normalized substring cannot map to a literal raw span."""
    normalized=field_layer.normalise(working)
    if not (0<=start<end<=len(normalized)):raise ValueError('normalized span outside scope')
    surface=normalized[start:end]
    if working==normalized:
        candidates=[(start,end)]
    else:
        prefix=[len(field_layer.normalise(working[:i])) for i in range(len(working)+1)]
        candidates=[(a,b) for a in range(bisect_left(prefix,start),bisect_right(prefix,start))
                    for b in range(bisect_left(prefix,end),bisect_right(prefix,end)) if a<b]
    candidates=[(a,b) for a,b in candidates if field_layer.normalise(original[a:b])==surface]
    if len(candidates)!=1:return None
    return candidates[0]


def annotate_scopes(chunk,review):
    text=chunk['text']
    if chunk['chunk_id']!=review['chunk_id'] or text_hash(text)!=review['text_sha256']:raise ValueError('review/corpus mismatch')
    scopes=[]
    if review.get('status')=='wiki_parser_marker_reconciled' and review.get('resolved_language') in ('en','zh'):
        clean,markers=mask_wiki_markers(text)
        if text_hash(clean)!=review.get('cleaned_text_sha256') or markers!=review.get('ignored_parser_markers'):raise ValueError('wiki marker replay differs')
        scopes.append((0,len(text),review['resolved_language'],clean,'wiki_body_with_parser_markers_masked'))
    else:
        for s in review.get('segments',[]):
            if s.get('language_from_compatible_source_tag') not in ('en','zh'):continue
            a,b=s['chunk_span']
            if type(a)is not int or type(b)is not int or not 0<=a<b<=len(text):raise ValueError('source field span invalid')
            if text_hash(text[a:b])!=s['text_sha256']:raise ValueError('source field text changed')
            working=text[a:b]
            if s.get('parser_markers_masked'):
                working,_=mask_wiki_markers(working)
                if text_hash(working)!=s.get('working_text_sha256'):raise ValueError('scoped wiki marker replay differs')
            scopes.append((a,b,s['language_from_compatible_source_tag'],working,s['field']))
    records=[]
    for a,b,language,working,kind in scopes:
        original=text[a:b];body=field_layer.normalise(working);fields={};rejected=[]
        for field in FIELDS:
            hits=field_layer._MATCHERS[field].find(body)
            evidence=[]
            for canonical,surface,start in hits:
                raw=original_span(original,working,start,start+len(surface))
                if raw is None:
                    rejected.append(dict(field=field,surface=surface,reason='no_unique_literal_original_span'));continue
                lo,hi=raw
                evidence.append(dict(value=canonical,normalized_surface=surface,normalized_scope_span=[start,start+len(surface)],
                                     chunk_span=[a+lo,a+hi],raw_surface=text[a+lo:a+hi],
                                     parent_span=[chunk['char_start']+a+lo,chunk['char_start']+a+hi],
                                     normalized_coordinate_system='nfkc_normalized_scope_unicode_characters',original_coordinate_system='original_unicode_characters',
                                     relation='mentioned_not_applicability',review_status='automatic_lexicon_mention_not_expert_verified'))
            fields[field]=dict(values=[e['value'] for e in evidence],evidence=evidence,null_reason=None if evidence else 'no_verified_lexicon_match_in_supported_scope')
        years=[]
        for match in re.finditer(r'(?<![0-9])(?:19[0-9]{2}|20[0-3][0-9])(?![0-9])',body):
            if int(match.group())>2035:continue
            raw=original_span(original,working,*match.span())
            if raw:
                lo,hi=raw;years.append(dict(year=int(match.group()),raw_surface=original[lo:hi],chunk_span=[a+lo,a+hi],relation='stated_year_not_validity'))
        records.append(dict(scope_chunk_span=[a,b],scope_parent_span=[chunk['char_start']+a,chunk['char_start']+b],
                            scope_kind=kind,source_language=language,scope_text_sha256=text_hash(original),normalized_working_sha256=text_hash(body),
                            fields=fields,year_mentions=years,rejected_matches=rejected))
    return dict(schema_version=VERSION,chunk_id=chunk['chunk_id'],doc_version=chunk['doc_version'],text_sha256=text_hash(text),
                source_family=chunk['source_family'],split=chunk['split'],scopes=records,status='scoped_mentions_available' if records else 'no_supported_scope',
                formal_R1=False,limitation='Mentions are not agronomic subject, recommendation region, applicability, factual validity or expert quality.')
