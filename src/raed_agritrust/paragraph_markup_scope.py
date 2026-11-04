"""Detect JATS constructs whose flattened text has unproven math fidelity.

Do not rewrite powers, invent missing units or claim the article is wrong.
Quarantine the containing paragraph until a versioned rich-text renderer is
validated. Ordinary chemical subscripts and citation superscripts are distinct.
"""
from collections import Counter
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET

from .data_pipeline.contract import normalize,text_hash
from .data_pipeline.jats import read
from .selection_view import unpack,verify

VERSION='jats-paragraph-math-scope-v1'
RICH_MATH={'inline-formula','disp-formula','tex-math','math'}


def tag(node):return node.tag.rsplit('}',1)[-1]


def inspect_node(node):
    reasons=set();superscripts=[];prefix=''
    if any(tag(n)in RICH_MATH for n in node.iter()):reasons.add('unvalidated_rich_math_flattening')
    original=''.join(node.itertext())
    if re.search(r'\d[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+',original):reasons.add('numeric_unicode_superscript_flattening')
    def walk(n):
        nonlocal prefix
        if n.text:prefix+=n.text
        for child in n:
            value=''.join(child.itertext()).strip()
            citation=any(tag(x)=='xref'for x in child.iter())
            if tag(child)=='sup'and not citation and re.fullmatch(r'[+\-−–]?\d+(?:\.\d+)?',value)and re.search(r'\d\s*$',prefix):
                reasons.add('numeric_base_superscript_flattening');superscripts.append(value)
            walk(child)
            if child.tail:prefix+=child.tail
    walk(node)
    return dict(reasons=sorted(reasons),numeric_superscript_values=superscripts,math_tags=sorted({tag(n)for n in node.iter()if tag(n)in RICH_MATH}))


def scan(root,source_dir):
    root=Path(root).resolve();db=sqlite3.connect((Path(source_dir)/'corpus.sqlite').as_uri()+'?mode=ro',uri=True);hashes={};evidence=[];counts=Counter();documents=0;rows=0
    try:
        for pkey, in db.execute('SELECT DISTINCT pkey FROM rows ORDER BY pkey'):
            members=[unpack(p)for p, in db.execute('SELECT payload FROM rows WHERE pkey=? ORDER BY ordinal',(pkey,))];first=members[0]
            path=verify(root,dict(path=first['upstream_locator']['path'],sha256=first['source_hash']));tree=ET.fromstring(read(path)['original_xml']);documents+=1
            for row in members:
                rows+=1;xpath=row['position']['xpath'];node=tree.find('.'+xpath[len('/article'):])
                if node is None or normalize(''.join(node.itertext()))!=row['text']or text_hash(row['text'])!=row['text_sha256']:raise ValueError('markup review does not resolve the exact original paragraph')
                finding=inspect_node(node)
                if not finding['reasons']:continue
                hashes[row['text_sha256']]=finding['reasons'];counts.update(finding['reasons'])
                evidence.append(dict(chunk_id=row['chunk_id'],text_sha256=row['text_sha256'],source_hash=row['source_hash'],source_path=row['upstream_locator']['path'],xpath=xpath,version=VERSION,**finding))
    finally:db.close()
    return dict(hashes=hashes,evidence=evidence,report=dict(version=VERSION,source_documents_scanned=documents,source_paragraphs_scanned=rows,quarantined_candidates=len(evidence),reasons=dict(counts),scope='Potential semantic loss in existing normalized view, not an assertion of incorrect source mathematics.'))
