"""Independent whole-text heading-event check, without publisher scope functions."""
from bisect import bisect_right
from collections import Counter
from contextlib import ExitStack, closing
from pathlib import Path
import json
import re
import sqlite3
import unicodedata

from .selection_view import View, verify, unpack
from .data_pipeline.contract import text_hash, digest
from .data_pipeline.wiki_sections import NON_PROSE_TITLES
from .data_pipeline.wiki_plaintext import parse


def reference_intervals(row):
    """Locate events in the whole text, then bind each to its enclosing syntax."""
    import mwparserfromhell as mw
    if mw.__version__ != '0.7.2':raise ValueError('pinned Wiki parser required')
    parsed,source=row['parsed'],row['source_text'];text=parsed['text']
    assert text_hash(source)==row['parent_doc_version']==parsed['source_text_sha256']
    assert text_hash(text)==parsed['text_sha256']
    offsets=[];cursor=raw_cursor=0
    for node in parsed['segments']:
        assert node['source_start']==raw_cursor and text_hash(source[node['source_start']:node['source_end']])==node['source_sha256']
        assert text[cursor:cursor+len(node['text'])]==node['text']
        offsets.append(cursor);cursor+=len(node['text']);raw_cursor=node['source_end']
    assert cursor==len(text) and raw_cursor==len(source)
    cache={};last={};events=[]
    canonical=lambda t:re.sub(r'\[参考[0-9]+\]','[参考#]',t.strip())
    for match in re.finditer(r'(?m)^(#{1,6})[ \t]+([^\n]+?)[ \t]*$',text):
        idx=bisect_right(offsets,match.start())-1
        node=parsed['segments'][idx]
        if node['node_kind']=='Text':continue
        if idx not in cache:
            raw=source[node['source_start']:node['source_end']]
            cache[idx]=[(h.level,canonical(parse(str(h.title))['text'])) for h in mw.parse(raw).filter_headings(recursive=True)]
        candidates=[i for i,(level,title) in enumerate(cache[idx]) if i>last.get(idx,-1) and level==len(match[1]) and title==canonical(match[2])]
        if not candidates:continue
        last[idx]=candidates[0];events.append((match.start(),len(match[1]),match[2].strip()))
    result=[];path=[];start=0
    for position,level,title in events:
        if position>start:result.append((start,position,list(path)))
        path=[h for h in path if h[0]<level]+[(level,title)];start=position
    if start<len(text):result.append((start,len(text),list(path)))
    return result


def verify_scope(root,reference):
    root=Path(root).resolve();report=json.loads(verify(root,reference).read_text())
    assert report['schema_version']=='selected-wiki-nonprose-audit-v1' and report['status']=='complete'
    for ref in report['dependencies']+[report['exclusions'],report['checked']]:verify(root,ref)
    source=json.loads(verify(root,report['source_view']).read_text())
    assert source['selection_sha256']==report['source_selection_sha256'] and source['corpus_sha256']==report['source_corpus_sha256']
    def load_rows(ref):
        with verify(root,ref).open() as f:rows=[json.loads(line) for line in f]
        assert len({r['chunk_id'] for r in rows})==len(rows)
        return {r['chunk_id']:r for r in rows}
    checked=load_rows(report['checked']);excluded=load_rows(report['exclusions']);observed=set();blocked=set();counts=Counter()
    titles=Counter()
    with ExitStack() as stack:
        view=View(root,source,root/'data/processed/acquisition-release'/source['output_id']);stack.callback(view.close)
        dbs={}
        def database(ref):
            if ref['path'] not in dbs:
                dbs[ref['path']]=stack.enter_context(closing(sqlite3.connect(verify(root,ref).as_uri()+'?mode=ro',uri=True)))
            return dbs[ref['path']]
        for cohort in source['inputs']:
            leaf=json.loads(verify(root,dict(path=cohort['consumption_path'],sha256=cohort['consumption_sha256'])).read_text())
            if not leaf.get('release_protocol','').startswith('wiki-selected-prose-release-'):continue
            pm=json.loads(verify(root,leaf['input_manifest']).read_text())
            parsed_db=database(dict(path=pm['database_path'],sha256=pm['database_sha256']));parent_db=database(leaf['source_parent_database']);previous=None
            for cid,pkey in view.db.execute('SELECT cid,pkey FROM selected WHERE cohort=? ORDER BY pkey,ordinal',(cohort['run_id'],)):
                chunk=view.get(cid);md=chunk['context_metadata_provenance']
                if pkey!=previous:
                    parent=unpack(parent_db.execute('SELECT payload FROM records WHERE rid=?',(md['parent_record_id'],)).fetchone()[0])
                    row=unpack(parsed_db.execute('SELECT payload FROM records WHERE id=?',(parent['record_id'],)).fetchone()[0])
                    original=unpack(database(row['original_source_ref']).execute('SELECT payload FROM records WHERE rid=?',(row['parent_record_id'],)).fetchone()[0])
                    assert digest(parent)==md['parent_payload_sha256'] and parent['content']['text']==row['parsed']['text']
                    assert original['content']['text']==row['source_text'] and original['source_hash']==chunk['source_hash']
                    intervals=reference_intervals(row);previous=pkey;counts['parents_checked']+=1
                a,b=chunk['char_start'],chunk['char_end'];assert parent['content']['text'][a:b]==chunk['text'] and text_hash(parent['content']['text'])==chunk['doc_version']
                expected=[]
                for lo,hi,path in intervals:
                    if a>=hi or b<=lo:continue
                    names=[name for _,name in path];assert names==chunk['position']['section_path']
                    bad=[name for name in names if ' '.join(unicodedata.normalize('NFC',name).casefold().split()) in NON_PROSE_TITLES]
                    if bad:expected.append(dict(parent_span=[max(a,lo),min(b,hi)],section_path=names,blocked_titles=bad))
                actual=checked[cid];observed.add(cid)
                assert actual['text_sha256']==text_hash(chunk['text']) and actual['doc_version']==chunk['doc_version']
                assert actual['parent_record_id']==parent['record_id'] and actual['parent_span']==[a,b] and actual['cohort']==cohort['run_id']
                assert actual['source_wikitext_sha256']==text_hash(row['source_text']) and actual['formal_R1'] is False
                assert [{k:v for k,v in span.items() if k!='headings'} for span in actual['non_prose_overlaps']]==expected
                assert actual['reason']==('non_prose_section' if expected else None)
                if expected:
                    assert excluded[cid]==actual;blocked.add(cid);titles.update({name for s in expected for name in s['blocked_titles']})
        assert observed==set(checked) and blocked==set(excluded)
    assert report['counts']==dict(counts,selected_wiki_chunks_checked=len(observed),excluded_selected_chunks=len(blocked))
    assert report['blocked_titles']==dict(titles)
    return blocked,dict(status='passed',all_selected_wiki_independently_evaluated=True,
                        exact_exclusion_ids_spans_and_paths_equal=True,counts=report['counts'],
                        scope='Whole-text event positions checked separately from publisher per-node scanning; shared frozen heading policy and pinned parser. Not expert or raw bz2 replay.')
