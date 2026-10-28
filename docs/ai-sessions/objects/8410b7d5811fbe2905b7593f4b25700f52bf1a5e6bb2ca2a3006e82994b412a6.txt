"""Versioned AGRIS boundary repair, restricted to already approved characters.

Single newlines are source layout, never sentence boundaries. This module is
separate from running, SHA-bound acquisition/normalization implementations.
"""
from collections import defaultdict
from copy import deepcopy
import re

from ..data_pipeline.contract import digest, text_hash

VERSION = 'agris-abstract-sentence-boundaries-v1'
VARIABLE = {'chunk_id', 'char_start', 'char_end', 'text', 'text_sha256',
            'chunker_version', 'position', 'oversize', 'quality_decision_ref'}


def complete_parent(rows):
    """Prove complete original coverage, including exact overlap agreement."""
    if not rows:
        raise ValueError('empty abstract group')
    rows = sorted(rows, key=lambda r: (r['char_start'], r['char_end']))
    fixed = {k: v for k, v in rows[0].items() if k not in VARIABLE}
    text = ''
    for row in rows:
        if {k: v for k, v in row.items() if k not in VARIABLE} != fixed:
            raise ValueError('abstract source, rights or frozen split fields differ')
        start, end, part = row['char_start'], row['char_end'], row['text']
        if (type(start) is not int or type(end) is not int or not 0 <= start < end
                or len(part) != end - start or text_hash(part) != row['text_sha256']):
            raise ValueError('invalid approved abstract span')
        if start > len(text):
            raise ValueError('incomplete approved parent coverage')
        overlap = min(end, len(text)) - start
        if text[start:start + overlap] != part[:overlap]:
            raise ValueError('approved abstract overlap mismatch')
        text += part[overlap:]
    if text_hash(text) != fixed['doc_version']:
        raise ValueError('approved coverage is not the complete frozen parent')
    return text


def ranges(text, target=1200, maximum=2000):
    """Non-overlapping, lossless spans; do not hard-slice long sentences.

    This is a conservative punctuation heuristic, not a semantic parser.
    Entire abstracts within the maximum remain together. Oversize indivisible
    sentences must be quarantined by the caller rather than silently sliced.
    """
    if not 0 < target <= maximum:
        raise ValueError('invalid abstract boundary settings')
    if not text:
        return []
    if len(text) <= maximum:
        return [(0, len(text))]
    ends = [m.end() for m in re.finditer(
        r'[。！？!?][”’\"\']*\s*|(?<=[^\d])\.(?=\s+[A-Z])\s*|\n[ \t]*\n', text)]
    if not ends or ends[-1] != len(text):
        ends.append(len(text))
    result, start, i = [], 0, 0
    while i < len(ends):
        j = i
        while j + 1 < len(ends) and ends[j] - start < target and ends[j + 1] - start <= maximum:
            j += 1
        end = ends[j]
        result.append((start, end))
        start, i = end, j + 1
    if len(result) > 1 and result[-1][1] - result[-2][0] <= maximum:
        result[-2:] = [(result[-2][0], result[-1][1])]
    return result


def repair(rows):
    """All-or-error: no new source approval or previously excluded content."""
    groups = defaultdict(list)
    for row in rows:
        if row.get('upstream_locator', {}).get('type') != 'agris':
            raise ValueError('repair accepts AGRIS metadata only')
        groups[(row['record_id'], row['doc_version'])].append(row)
    output = []
    for members in groups.values():
        text = complete_parent(members)
        lineage = dict(version=VERSION, original_chunk_ids=sorted(r['chunk_id'] for r in members),
                       original_quality_refs=sorted({r['quality_decision_ref'] for r in members}),
                       approved_parent_sha256=text_hash(text), approved_parent_chars=len(text),
                       no_new_source_characters=True)
        for start, end in ranges(text):
            if end - start > 2000:
                raise ValueError('oversize indivisible sentence requires quarantine, not slicing')
            row = deepcopy(members[0])
            part = text[start:end]
            row.update(text=part, char_start=start, char_end=end, text_sha256=text_hash(part),
                       chunker_version=VERSION, oversize=False,
                       chunk_id=digest([row['doc_id'], text_hash(text), VERSION, start, end, text_hash(part)]),
                       position=dict(coordinate_system='normalized_content_text_unicode_characters',
                                     section=0, paragraph=text[:start].count('\n\n')),
                       boundary_repair=lineage,
                       content_completeness='complete_title_and_abstract' if start == 0 and end == len(text) else 'parent_fragment',
                       quality_decision_ref=digest(dict(boundary_repair=lineage, start=start, end=end,
                                                       decision='approved_coverage_preserved_boundary_only')))
            output.append(row)
    return output
