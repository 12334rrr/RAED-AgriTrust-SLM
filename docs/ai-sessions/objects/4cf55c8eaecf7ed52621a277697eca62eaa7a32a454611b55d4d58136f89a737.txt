"""Source-exact Wiki paragraph packs for purpose review, with no grant here."""
import re

from .contract import digest, text_hash
from .wiki_prose_scope import paragraphs

VERSION='wiki-source-paragraph-pack-v3'
NON_PROSE=re.compile(r'^(?:references|bibliography|external links|see also|notes|further reading|sources|works cited|参考文献|參考文獻|参考资料|參考資料|外部链接|外部連結|参见|參見|注释|註釋|注釋|注解|注釈|延伸阅读|延伸閱讀)\s*$',re.I)


def project(row, rules, cfg):
    target,maximum=cfg['target_chars'],cfg['soft_max_chars']
    if type(target)is not int or type(maximum)is not int or not 20<=target<=maximum:
        raise ValueError('invalid source paragraph packing limits')
    if cfg.get('overlap_paragraphs')!=0:raise ValueError('Wiki packs cannot introduce overlap padding')
    if not cfg.get('additional_risk_pattern'):raise ValueError('full-parent additional risk policy required')
    text=row['parsed']['text'];doc_version=text_hash(text);parent_extra_risk=bool(re.search(cfg['additional_risk_pattern'],text,re.I))
    version=VERSION+':'+digest(dict(packing=cfg,quality_rules=rules.cfg))
    section=[];decisions=[];ranges=[];pending=None
    def flush():
        nonlocal pending
        if pending is not None:ranges.append(pending);pending=None
    for item in paragraphs(row):
        a,b=item['start'],item['end'];value=text[a:b];codes=set(item['scope_codes'])
        heading=re.fullmatch(r'\s*(#{1,6})[ \t]+([^\n]+?)\s*',value)
        if heading:
            level=len(heading[1]);title=heading[2].strip()
            section=[part for part in section if part[0]<level]
            unresolved=bool(codes-{'heading_not_standalone_prose','too_short'})
            section.append((level,title,unresolved))
        if any(NON_PROSE.fullmatch(part[1])for part in section):codes.add('non_prose_section')
        if any(part[2]for part in section):codes.add('unresolved_section_heading')
        if re.search(r'(?m)^[ \t]*[*#;:]',value):codes.add('list_or_definition_not_plain_prose')
        if not item['parent_quality_candidate']:codes.add('original_parent_quality_not_candidate')
        if parent_extra_risk:codes.add('additional_full_parent_risk_signal')
        path=[part[1]for part in section]
        decisions.append(dict(paragraph_id=item['paragraph_id'],start=a,end=b,scope_codes=sorted(codes),section_path=path))
        if codes:flush();continue
        if pending is not None:
            gap=text[pending['end']:a]
            if (path!=pending['section_path']or gap.strip()or pending['end']-pending['start']>=target
                    or b-pending['start']>maximum):flush()
        if pending is None:pending=dict(start=a,end=b,section_path=path,paragraph_ids=[item['paragraph_id']])
        else:pending['end']=b;pending['paragraph_ids'].append(item['paragraph_id'])
    flush();chunks=[]
    for span in ranges:
        a,b=span['start'],span['end'];value=text[a:b];quality=rules.judge(dict(text=value),dict(language=row['language']),'document')
        terminal=re.sub(r'(?:\[参考\d+\]\s*)+$','',value.rstrip()).rstrip()
        if not re.search(r'[。.!?！？][)\]}]*$',terminal):
            quality['reason_codes'].append('paragraph_end_not_terminal_punctuation')
            if quality['terminal_state']=='content_candidate':quality.update(terminal_state='needs_review',status='needs_review')
        sha=text_hash(value)
        chunk=dict(schema_version='unified-chunk-v1',chunker_version=version,
            chunk_id=digest([row['doc_id'],doc_version,version,a,b,sha]),record_id=row['record_id'],doc_id=row['doc_id'],
            doc_version=doc_version,source_id=row['source_id'],source_hash=row['source_hash'],source_family=row['source_family'],
            split=row['split'],split_group_id=row['split_group_id'],text=value,text_sha256=sha,char_start=a,char_end=b,
            title_path=[row['title'],*span['section_path']],oversize=b-a>maximum,
            position=dict(coordinate_system='frozen_parsed_text_unicode_characters',section_path=span['section_path']),
            wiki_prose_basis=dict(parsed_record_id=row['record_id'],original_parent_record_id=row['parent_record_id'],
                original_wikitext_sha256=row['parent_doc_version'],parsed_text_sha256=doc_version,paragraph_ids=span['paragraph_ids'],
                overlap_paragraphs=0,scope_version=VERSION),
            projection_quality=quality,purpose_review_pending=True)
        chunks.append(chunk)
    return dict(chunks=chunks,paragraph_decisions=decisions,chunker_version=version,
        scope='Source-exact paragraph packs only. Per-pack topic/PII/risk recheck, original parent gate preserved. No source permission or R1 grant.')
