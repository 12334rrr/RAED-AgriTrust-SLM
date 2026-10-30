"""Lossless sentence/paragraph spans for candidate inspection, not NLP labels.

No length threshold or clipping: a long indivisible unit remains long. Offsets
refer to the frozen parsed text, not the upstream wikitext or an approved chunk.
"""
import re

VERSION = 'lossless-reading-units-v1'
BOUNDARY = re.compile(r'''[。！？!?][”’"')\]]*(?:\[参考\d+\])*\s*|\.[”’"')\]]*(?:\[参考\d+\])*(?=\s+[“‘"']*[A-Z\u4e00-\u9fff]|\s*$)\s*|\n[ \t]*\n+''')
ABBREVIATION = re.compile(r'(?i:\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|e\.g|i\.e|Fig|Figs|No|Nos|Eq|Eqs|et al)\.)$|(?<![\w/])(?:[A-Z]\.|(?:[A-Za-z]\.){2,})$')


def units(text):
    """Return exact contiguous spans; punctuation boundaries are heuristic."""
    if not isinstance(text, str):
        raise TypeError('parsed text must be a string')
    start = 0
    for match in BOUNDARY.finditer(text):
        end = match.end()
        if text[match.start()] == '.' and ABBREVIATION.search(text[max(0,match.start()-160):match.start()+1]):
            continue
        if not text[start:end].strip():
            continue
        kind = 'paragraph' if text[match.start()] == '\n' else 'punctuation'
        yield dict(start=start, end=end, text=text[start:end], boundary=kind)
        start = end
    if start < len(text):
        yield dict(start=start, end=len(text), text=text[start:], boundary='end_of_available_text')
