"""Conservative scope of flattened JATS blocks, including nested media.

The archival v1 parser intentionally preserves original text. A paragraph's
itertext can contain a nested table/figure even when its own XPath says p.
This checker excludes the whole containing block rather than guessing offsets
inside its flattened text, or inferring a third-party reuse permission.
"""
import re

from .contract import normalize

VERSION = 'jats-nested-media-scope-v1'
EXCLUDED = frozenset(('table-wrap', 'table', 'fig', 'graphic', 'media', 'caption',
                      'supplementary-material'))
XPATH = re.compile(r'/article(?:/[A-Za-z][A-Za-z0-9_-]*(?:\[[1-9][0-9]*\])?)+')


def excluded_blocks(root, text, positions):
    """Verify source block mapping and return conservative excluded ranges."""
    result = []
    for position in positions:
        if position['kind'] not in ('p', 'title'):
            continue
        path = position['xpath']
        if not XPATH.fullmatch(path):
            raise ValueError('unsupported frozen JATS XPath')
        node = root.find('.' + path[len('/article'):])
        if node is None:
            raise ValueError('frozen source XPath no longer resolves')
        a, b = position['char_start'], position['char_end']
        if (type(a) is not int or type(b) is not int or not 0 <= a < b <= len(text)
                or normalize(''.join(node.itertext())) != text[a:b]):
            raise ValueError('frozen JATS block differs from parent text')
        tags = sorted({child.tag for child in node.iter() if child.tag in EXCLUDED})
        if tags:
            result.append(dict(char_start=a, char_end=b, xpath=path,
                               excluded_descendant_tags=tags,
                               reason='flattened_block_contains_excluded_media'))
    return result


def overlaps(blocks, start, end):
    return [block for block in blocks
            if min(block['char_end'], end) > max(block['char_start'], start)]
