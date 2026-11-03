"""Short-span diagnostics: never join unrelated QAs or infer missing numbers."""
import re

VERSION='short-source-context-review-v2'
METADATA=re.compile(r'^(?:conflict of interest(?: statement)?\s+(?:none declared|the authors declare no conflicts? of interest)\.?|source of support:\s*none\s+conflict of interest:\s*none\.?|license:\s*cc by 4\.0\s+https?://creativecommons\.org/licenses/by/4\.0/?)$',re.I)
CITATION=re.compile(r'^(?:(?:sci\.\s*)?rep\.\s*\d+\s*,?\s*\d+;\s*doi:\s*10\.[^ ]+\s*\([0-9]{4}\)\.?|https?://doi\.org/\S+\s*\([^)]*\)\.?)$',re.I)
SUBJECT_DEPENDENT=re.compile(r'^(?:有[0-9一二三四五六七八九十]|该|其|当地|这里|其中|目前|本村|It\b|They\b|This\b|These\b|There\b)',re.I)


def disposition(chunk,parent,role):
    body=parent['content']['text'];a,b=chunk['char_start'],chunk['char_end'];text=chunk['text'];clean=text.strip()
    if not 0<=a<b<=len(body) or body[a:b]!=text:raise ValueError('short span/parent mismatch')
    if len(clean)>=80:raise ValueError('not in the frozen under-80 character diagnostic')
    result=dict(chunk_id=chunk['chunk_id'],parent_span=[a,b],trimmed_chars=len(clean),whole_available_parent=a==0 and b==len(body),
                role=role,source_hash=chunk['source_hash'],doc_version=chunk['doc_version'],formal_R1=False,
                semantic_independence='not_measured',factual_accuracy='not_measured',automatic_merge_performed=False)
    if role=='ordinary_qa':
        status='ordinary_qa_not_original_knowledge'
    elif METADATA.fullmatch(' '.join(clean.split())):
        status='publication_metadata_not_standalone_agronomic_evidence'
    elif CITATION.fullmatch(' '.join(clean.split())):
        status='citation_or_dataset_link_requires_source_content'
    else:
        # Wiki parents can retain upstream wikitext coordinates. They are not
        # interchangeable with this parsed JATS text-view position contract.
        positions=parent['metadata'].get('source_positions',[]) if parent.get('upstream_locator',{}).get('type')=='jats_xml' else []
        nodes=[p for p in positions if p.get('char_start',0)<b and p.get('char_end',0)>a]
        if nodes and all(p.get('kind')=='title' for p in nodes):
            status='heading_requires_body_context'
        elif SUBJECT_DEPENDENT.search(clean):
            status='subject_requires_bound_parent_context'
        elif clean.endswith((':','：')):
            status='lead_in_requires_following_context'
        elif re.search(r'[。.!?！？][)\]”’]*$',clean):
            status='short_sentence_shape_not_a_quality_failure'
        else:
            status='short_source_span_requires_review'
    result['disposition']=status
    result['suspect_numeric_surface']=bool(re.search(r'[0-9]+\([Xx]\)|巧[0-9]+\.[0-9]',clean))
    result['numeric_repair_performed']=False
    return result
