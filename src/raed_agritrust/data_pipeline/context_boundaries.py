"""Measure selected source coverage without inventing missing source text.

Reading-unit and word boundaries are diagnostics, not linguistic or factual
acceptance. All counts use Unicode character coordinates in one frozen parent.
"""
import unicodedata

from .reading_units import units


VERSION = 'selected-parent-coverage-diagnostics-v1'


def latin_word_character(char):
    return char.isdecimal() or unicodedata.name(char, '').startswith('LATIN ')


def coverage(text, spans):
    """Return union/gaps and boundary signals, retaining overlap only once."""
    if not isinstance(text, str):
        raise TypeError('parent text must be a string')
    spans = list(spans)
    merged = []
    starts, ends = {0}, {len(text)}
    for unit in units(text):
        value = unit['text']
        starts.add(unit['start'] + len(value) - len(value.lstrip()))
        ends.add(unit['end'] - len(value) + len(value.rstrip()))
    start_inside_word = end_inside_word = start_inside_unit = end_inside_unit = 0
    for a, b in spans:
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(text):
            raise ValueError('invalid source span')
        value = text[a:b]
        left = a + len(value) - len(value.lstrip())
        right = b - len(value) + len(value.rstrip())
        start_inside_unit += bool(value.strip()) and left not in starts
        end_inside_unit += bool(value.strip()) and right not in ends
        start_inside_word += 0 < a < len(text) and all(map(latin_word_character, text[a-1:a+1]))
        end_inside_word += 0 < b < len(text) and all(map(latin_word_character, text[b-1:b+1]))
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    gaps = []
    cursor = 0
    for a, b in merged:
        if cursor < a:
            gaps.append([cursor, a])
        cursor = b
    if cursor < len(text):
        gaps.append([cursor, len(text)])
    covered = sum(b-a for a, b in merged)
    missing = sum(b-a for a, b in gaps)
    nonwhite = sum(sum(not c.isspace() for c in text[a:b]) for a, b in gaps)
    if covered + missing != len(text):
        raise ValueError('coverage conservation failed')
    return dict(parent_chars=len(text), selected_chunks=len(spans), source_spans=merged,
                gaps=gaps, covered_chars=covered, missing_chars=missing,
                missing_nonwhitespace_chars=nonwhite,
                complete_archived_parent=not gaps,
                all_nonwhitespace_covered=nonwhite == 0,
                overlap_chars=sum(b-a for a, b in spans)-covered,
                start_inside_latin_word=start_inside_word,
                end_inside_latin_word=end_inside_word,
                start_inside_reading_unit=start_inside_unit,
                end_inside_reading_unit=end_inside_unit)
