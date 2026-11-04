"""Literal public-notice transcription candidates; never pesticide-use gold."""
import re

VERSION='public-pesticide-notice-transcription-v1'
CUE=re.compile(r'maximum\s+(?:individual\s+|total\s+)?dose|latest\s+time\s+of\s+application|before\s+harvest|withdrawal|authorisation\s+ends|other\s+specific\s+restrictions|maximum\s+number\s+of\s+treatments',re.I)


def file_kind(data):
    if data.startswith(b'%PDF-'):return 'pdf'
    if data.startswith(bytes.fromhex('d0cf11e0a1b11ae1'))and 'WordDocument'.encode('utf-16le')in data:return 'legacy_word_compound'
    raise ValueError('unsupported or unverified public notice container')


def field_cues(text):
    """Exact extracted-text windows only; a cue is not an extracted dose value."""
    result=[]
    for hit in CUE.finditer(text):
        a=text.rfind('\n',0,hit.start())+1;b=text.find('\n',hit.end())
        if b<0:b=len(text)
        result.append(dict(cue=hit[0],cue_span=[hit.start(),hit.end()],text=text[a:b],page_text_span=[a,b],coordinate_system='extracted_page_unicode_characters_not_original_pdf_glyphs',interpreted_value=None,expert_review_status='none'))
    return result
