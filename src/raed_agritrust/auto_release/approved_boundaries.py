"""Coherent AGRIS spans confined to previously approved source coverage."""
from bisect import bisect_left, bisect_right
from copy import deepcopy
import re

from .abstract_boundaries import VARIABLE, ranges
from ..data_pipeline.contract import digest,text_hash

VERSION='agris-approved-sentence-boundaries-v2'
BOUNDARY=re.compile(r'[。！？!?][”’"\']*\s*|(?<=[^\d])\.(?=\s+[A-Z])\s*|\n[ \t]*\n')


def resegment(rows,parent_text):
    if not rows:raise ValueError('empty approved group')
    rows=sorted(rows,key=lambda r:(r['char_start'],r['char_end']))
    first=rows[0];fixed={k:v for k,v in first.items()if k not in VARIABLE}
    if text_hash(parent_text)!=first['doc_version']:raise ValueError('full frozen parent version mismatch')
    intervals=[]
    for row in rows:
        if {k:v for k,v in row.items()if k not in VARIABLE}!=fixed:raise ValueError('inherited source/rights/split fields differ')
        a,b=row['char_start'],row['char_end']
        if not 0<=a<b<=len(parent_text)or parent_text[a:b]!=row['text']or text_hash(row['text'])!=row['text_sha256']:
            raise ValueError('approved span differs from frozen full parent')
        if intervals and a<=intervals[-1][1]:intervals[-1][1]=max(intervals[-1][1],b)
        else:intervals.append([a,b])
    edges=sorted({0,len(parent_text),*(m.end()for m in BOUNDARY.finditer(parent_text))})
    out=[];removed=[]
    original_ids=sorted(r['chunk_id']for r in rows)
    original_quality=sorted({r['quality_decision_ref']for r in rows})
    for a,b in intervals:
        start=edges[bisect_left(edges,a)];end=edges[bisect_right(edges,b)-1]
        if start>=end:
            removed.append(dict(start=a,end=b,reason='no_complete_sentence_within_approved_coverage'));continue
        if start>a:removed.append(dict(start=a,end=start,reason='leading_incomplete_sentence'))
        if end<b:removed.append(dict(start=end,end=b,reason='trailing_incomplete_sentence'))
        for local_a,local_b in ranges(parent_text[start:end]):
            x,y=start+local_a,start+local_b;part=parent_text[x:y]
            if y-x>2000:
                removed.append(dict(start=x,end=y,reason='oversize_indivisible_sentence'));continue
            if len(part.strip())<100:
                removed.append(dict(start=x,end=y,reason='insufficient_coherent_content'));continue
            lineage=dict(version=VERSION,original_chunk_ids=original_ids,original_quality_refs=original_quality,
                         approved_parent_sha256=first['doc_version'],approved_parent_chars=len(parent_text),
                         no_new_source_characters=True,original_approved_intervals=intervals)
            row=deepcopy(first);sha=text_hash(part)
            row.update(chunk_id=digest([row['doc_id'],row['doc_version'],VERSION,x,y,sha]),text=part,text_sha256=sha,
                       char_start=x,char_end=y,chunker_version=VERSION,oversize=False,boundary_repair=lineage,
                       position=dict(coordinate_system='normalized_content_text_unicode_characters',section=0,paragraph=parent_text[:x].count('\n\n')),
                       content_completeness='complete_title_and_abstract'if(x,y)==(0,len(parent_text))else'approved_parent_fragment',
                       quality_decision_ref=digest(dict(version=VERSION,lineage=lineage,start=x,end=y,decision='approved_source_sentence_coverage_only')))
            out.append(row)
    decision=dict(parent_record_id=first['record_id'],parent_doc_version=first['doc_version'],parent_chars=len(parent_text),
                  old_chunk_ids=original_ids,old_approved_intervals=intervals,new_chunk_ids=[r['chunk_id']for r in out],
                  new_spans=[[r['char_start'],r['char_end']]for r in out],removed_spans=removed,
                  complete_approved_parent=intervals==[[0,len(parent_text)]])
    return out,decision


def audit_group(original,revised,parent_text,decision):
    """Independently account for every old approved character exactly once.

    Source characters may move to a recorded quarantine span, never expand.
    The verifier does not call resegment or the publisher's packing algorithm.
    """
    first=original[0];n=len(parent_text)
    if text_hash(parent_text)!=first['doc_version']:raise ValueError('audited parent version mismatch')
    if (decision['parent_record_id']!=first['record_id']or decision['parent_doc_version']!=first['doc_version']
            or decision['parent_chars']!=n or decision['old_chunk_ids']!=sorted(r['chunk_id']for r in original)
            or decision['new_chunk_ids']!=[r['chunk_id']for r in revised]
            or decision['new_spans']!=[[r['char_start'],r['char_end']]for r in revised]):raise ValueError('decision identity/count mismatch')
    approved=bytearray(n);accounted=bytearray(n)
    for row in original:
        a,b=row['char_start'],row['char_end']
        if not 0<=a<b<=n or parent_text[a:b]!=row['text']or text_hash(row['text'])!=row['text_sha256']:raise ValueError('old source span mismatch')
        approved[a:b]=b'1'*(b-a)
    edges={0,n,*(m.end()for m in BOUNDARY.finditer(parent_text))}
    fixed={k:v for k,v in first.items()if k not in VARIABLE}
    for row in revised:
        a,b=row['char_start'],row['char_end'];sha=text_hash(row['text'])
        if (a not in edges or b not in edges or not 100<=b-a<=2000 or parent_text[a:b]!=row['text']
                or sha!=row['text_sha256'] or row['chunk_id']!=digest([row['doc_id'],row['doc_version'],VERSION,a,b,sha])
                or any(v!=49 for v in approved[a:b])or any(accounted[a:b])):raise ValueError('unapproved, overlapping or incoherent revised span')
        extras={'boundary_repair','content_completeness'}
        if {k:v for k,v in row.items()if k not in VARIABLE|extras}!=fixed:raise ValueError('source rights or split metadata changed')
        lineage=row['boundary_repair']
        if (lineage['original_chunk_ids']!=sorted(r['chunk_id']for r in original)
                or lineage['original_quality_refs']!=sorted({r['quality_decision_ref']for r in original})
                or lineage['approved_parent_sha256']!=first['doc_version']or lineage['approved_parent_chars']!=n
                or lineage['no_new_source_characters']is not True or lineage['version']!=VERSION
                or row['chunker_version']!=VERSION or row['oversize']is not False
                or row['quality_decision_ref']!=digest(dict(version=VERSION,lineage=lineage,start=a,end=b,decision='approved_source_sentence_coverage_only'))
                or row['position']!=dict(coordinate_system='normalized_content_text_unicode_characters',section=0,paragraph=parent_text[:a].count('\n\n'))
                or row['content_completeness']!=('complete_title_and_abstract'if(a,b)==(0,n)else'approved_parent_fragment')):raise ValueError('lineage or completeness declaration changed')
        accounted[a:b]=b'1'*(b-a)
    for span in decision['removed_spans']:
        a,b=span['start'],span['end'];reason=span['reason']
        if not 0<=a<b<=n or any(v!=49 for v in approved[a:b])or any(accounted[a:b]):raise ValueError('quarantine coverage mismatch')
        if reason=='oversize_indivisible_sentence' and (b-a<=2000 or any(a<x<b for x in edges)):raise ValueError('false oversize exclusion')
        if reason=='insufficient_coherent_content' and len(parent_text[a:b].strip())>=100:raise ValueError('false short-content exclusion')
        if reason=='leading_incomplete_sentence' and (a in edges or b not in edges or any(a<x<b for x in edges)):raise ValueError('false leading exclusion')
        if reason=='trailing_incomplete_sentence' and (a not in edges or b in edges or any(a<x<b for x in edges)):raise ValueError('false trailing exclusion')
        if reason=='no_complete_sentence_within_approved_coverage' and any(a<=x<y<=b for x,y in zip(sorted(edges),sorted(edges)[1:])):raise ValueError('complete sentence wrongly excluded')
        if reason not in ('oversize_indivisible_sentence','insufficient_coherent_content','leading_incomplete_sentence','trailing_incomplete_sentence','no_complete_sentence_within_approved_coverage'):raise ValueError('unknown exclusion reason')
        accounted[a:b]=b'1'*(b-a)
    if approved!=accounted:raise ValueError('approved source characters disappeared without recorded quarantine')
