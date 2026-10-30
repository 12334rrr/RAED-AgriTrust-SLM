"""Independent ancestor-walk replay of a frozen JATS scope exclusion set."""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
import json
from pathlib import Path
import re
import sqlite3
import xml.etree.ElementTree as ET
import zlib

from ..data_pipeline.contract import file_hash, normalize


def verify_scope(root, reference):
    root=Path(root).resolve();checked={}
    def check(ref):
        p=(root/ref['path']).resolve()
        if not p.is_relative_to(root):raise ValueError('source outside private root')
        if str(p)in checked and checked[str(p)]!=ref['sha256']:raise ValueError('conflicting source hash')
        if file_hash(p)!=ref['sha256']:raise ValueError('scope reference changed')
        checked[str(p)]=ref['sha256'];return p
    report=json.loads(check(reference).read_text())
    if report.get('status')!='complete'or report.get('schema_version')!='jats-nested-media-scope-v1':raise ValueError('incomplete scope audit')
    m=json.loads(check(report['source_view']).read_text());name=m['output_id']
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',name):raise ValueError('invalid source identity')
    selection=check(dict(path=f'data/processed/acquisition-release/{name}/selection.sqlite',sha256=report['source_selection_sha256']))
    if report['source_selection_sha256']!=m['selection_sha256']or report['source_corpus_sha256']!=m['corpus_sha256']:raise ValueError('source identity mismatch')
    claimed={}
    with check(report['exclusions']).open()as src:
        for line in src:
            item=json.loads(line);cid=item['chunk_id']
            if cid in claimed:raise ValueError('duplicate excluded ID')
            claimed[cid]=item
    raw_bindings=json.loads(check(report['raw_bindings']).read_text())
    expected={};counts=Counter();originals={};parents={};handles={}
    forbidden={'table-wrap','table','fig','graphic','media','caption','supplementary-material'}
    def canonical(path):
        if not path.startswith('/article/'):raise ValueError('invalid position root')
        return '/article/'+ '/'.join(part if '['in part else part+'[1]'for part in path[len('/article/'):].split('/'))
    with ExitStack()as stack:
        db=stack.enter_context(closing(sqlite3.connect(selection.as_uri()+'?mode=ro',uri=True)))
        for pkey,payload,n in db.execute('SELECT m.pkey,m.payload,count(*) FROM metadata m JOIN selected s ON s.pkey=m.pkey GROUP BY m.pkey'):
            md=json.loads(zlib.decompress(payload));pref=md['parent_reference']
            if pref['path']not in parents:
                p=check(pref);parents[pref['path']]=stack.enter_context(closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)))
            parent=json.loads(zlib.decompress(parents[pref['path']].execute('SELECT payload FROM records WHERE rid=?',(md['parent_record_id'],)).fetchone()[0]))
            counts['parents']+=1;counts['chunks']+=n
            if parent['upstream_locator'].get('type')!='jats_xml':continue
            counts['jats_parents']+=1;counts['jats_chunks']+=n
            rawref=dict(path=parent['upstream_locator']['path'],sha256=parent['source_hash'])
            rawpath=check(rawref);originals[rawref['path']]=rawref
            xml=rawpath.read_text(encoding='utf-8-sig')
            if re.search(r'<!\s*ENTITY|<!DOCTYPE[^>]*\[',xml,re.I):raise ValueError('unsafe original XML')
            tree=ET.fromstring(xml);nodes={};unsafe=defaultdict(set)
            if tree.tag!='article':raise ValueError('unexpected original XML root')
            def walk(node,path,ancestors):
                if node.tag in ('p','title','article-title'):nodes[path]=node;ancestors=ancestors+(path,)
                if node.tag in forbidden:
                    for owner in ancestors:unsafe[owner].add(node.tag)
                numbers=Counter()
                for child in node:
                    numbers[child.tag]+=1;walk(child,path+'/'+child.tag+'['+str(numbers[child.tag])+']',ancestors)
            walk(tree,'/article',())
            bad=[];text=parent['content']['text']
            for position in parent['metadata']['source_positions']:
                if position['kind']not in ('p','title'):continue
                path=canonical(position['xpath']);node=nodes.get(path)
                if node is None:raise ValueError('independent XPath mapping missing')
                a,b=position['char_start'],position['char_end']
                if normalize(''.join(node.itertext()))!=text[a:b]:raise ValueError('independent source position mismatch')
                if unsafe.get(path):
                    bad.append(dict(char_start=a,char_end=b,xpath=position['xpath'],excluded_descendant_tags=sorted(unsafe[path]),reason='flattened_block_contains_excluded_media'))
            counts['nested_media_blocks']+=len(bad)
            if bad:counts['parents_with_nested_media_blocks']+=1
            for cid,origin,cohort,offset,size in db.execute('SELECT cid,origin,cohort,byte_offset,byte_length FROM selected WHERE pkey=?',(pkey,))if bad else []:
                if origin not in handles:handles[origin]=stack.enter_context((root/m['index_sources'][origin]['corpus_path']).open('rb'))
                h=handles[origin];h.seek(offset);row=json.loads(h.read(size));a,b=row['char_start'],row['char_end']
                hit=[p for p in bad if a<p['char_end']and b>p['char_start']]
                if not hit:continue
                if row['chunk_id']!=cid or row['source_hash']!=parent['source_hash']or text[a:b]!=row['text']:raise ValueError('independent selected source mismatch')
                expected[cid]=dict(chunk_id=cid,cohort=cohort,parent_key=pkey,record_id=parent['record_id'],source_path=rawref['path'],source_hash=rawref['sha256'],char_start=a,char_end=b,blocks=hit,reason='flattened_block_contains_excluded_media')
            if counts['parents']%50000==0:print('reference ancestor walk',counts['parents'],len(expected),flush=True)
    counts['excluded_selected_chunks']=len(expected)
    if expected!=claimed or dict(counts)!=report['counts']:raise ValueError('independent exclusion set/counts disagree')
    if counts['parents']!=m['parent_contexts']or counts['chunks']!=m['index_eligible_chunks']:raise ValueError('incomplete source membership')
    if {r['path']:r for r in raw_bindings}!=originals:raise ValueError('incomplete original source bindings')
    for path,sha in checked.items():
        if file_hash(Path(path))!=sha:raise ValueError('scope source changed during replay')
    return set(expected),dict(status='passed',all_source_parents_independently_evaluated=True,
        exact_exclusion_ids_fields_blocks_and_counts_equal=True,counts=dict(counts),
        algorithm='Independent XML ancestor walk and explicit canonical sibling-number paths; no publisher block checker used.',
        module_sha256=file_hash(Path(__file__)))
