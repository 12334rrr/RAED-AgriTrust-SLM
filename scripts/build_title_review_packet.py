"""Bind provisional title blocks to exact source abstracts and selected spans."""
import argparse,json,re,sqlite3,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.selection_view import View,unpack,verify
from raed_agritrust.data_pipeline.contract import digest,text_hash
from raed_agritrust.data_pipeline import jats
from raed_agritrust.language_reconciliation import agris_ranges
import raed_agritrust.language_reconciliation as language_module


def run(root,title_release,run_id):
    root=Path(root).resolve();title_release=Path(title_release).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid review packet ID')
    dest=root/'data/processed/title-review-packets'/run_id;dest.mkdir(parents=True,exist_ok=False)
    tm=json.loads((title_release/'manifest.json').read_text());blocked_ref=next(r for r in tm['outputs'] if r['path'].endswith('/blocked-title-review.jsonl'));verify_binding(root,blocked_ref)
    ptrp=root/'data/manifests/active-consolidated-index.json';ptr=json.loads(ptrp.read_text());mp=verify(root,dict(path=ptr['consumption_path'],sha256=ptr['consumption_sha256']));m=json.loads(mp.read_text());base=root/'data/processed/acquisition-release'/ptr['run_id']
    if tm['active_snapshot']!=ptr['run_id'] or tm['corpus_sha256']!=m['corpus_sha256'] or tm['selection_sha256']!=m['selection_sha256']:raise ValueError('packet source snapshot differs')
    refs=[binding(root,p) for p in (title_release/'manifest.json',ptrp,mp,Path(__file__),Path(jats.__file__),Path(language_module.__file__))]+[blocked_ref]
    counts=Counter();dbs={};raw={};seen=set();view=View(root,m,base);output=dest/'review.jsonl'
    try:
        with (root/blocked_ref['path']).open()as source,output.open('x',encoding='utf-8')as out:
            for line in source:
                item=json.loads(line);pkey=item['parent_key']
                if pkey in seen:raise ValueError('duplicate review parent')
                seen.add(pkey);ref=item['parent_reference']
                if ref['path'] not in dbs:
                    path=verify(root,ref);refs.append(binding(root,path));dbs[ref['path']]=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
                parent=unpack(dbs[ref['path']].execute('SELECT payload FROM records WHERE rid=?',(item['parent_record_id'],)).fetchone()[0]);body=parent['content']['text']
                if digest(parent)!=item['parent_payload_sha256'] or text_hash(parent['content']['title'])!=item['title_sha256']:raise ValueError('packet parent/title changed')
                abstracts=[];typ=parent['upstream_locator']['type']
                if typ=='agris':
                    for field in agris_ranges(parent):
                        if field['field']!='abstract' or not field['text']:continue
                        a,b=field['start'],field['end'];abstracts.append(dict(text=body[a:b],parent_span=[a,b],text_sha256=text_hash(body[a:b]),source_language_tag=field['source_language_tag'],basis='exact_archived_agris_abstract_field'))
                    counts['agris_field_parents']+=1
                elif typ=='jats_xml':
                    loc=parent['upstream_locator']
                    if loc['path'] not in raw:
                        path=verify(root,dict(path=loc['path'],sha256=parent['source_hash']));refs.append(binding(root,path));raw[loc['path']]=jats.content(jats.read(path))
                    content,metadata,_,original=raw[loc['path']]
                    if content!=parent['content'] or metadata['source_positions']!=parent['metadata']['source_positions'] or text_hash(original)!=parent['original_text_hash']:raise ValueError('packet raw JATS replay differs')
                    for position in metadata['source_positions']:
                        if not position['xpath'].startswith('/article/front/article-meta/abstract'):continue
                        a,b=position['char_start'],position['char_end'];abstracts.append(dict(text=body[a:b],parent_span=[a,b],text_sha256=text_hash(body[a:b]),xpath=position['xpath'],basis='raw_xml_replayed_abstract_text_view_node'))
                    counts['jats_raw_parents']+=1
                selected=[];all_ids=[]
                for cid, in view.db.execute('SELECT cid FROM selected WHERE pkey=? ORDER BY ordinal',(pkey,)):
                    all_ids.append(cid)
                    if len(selected)<3:
                        row=view.get(cid);a,b=row['char_start'],row['char_end']
                        if body[a:b]!=row['text']:raise ValueError('packet selected span differs')
                        selected.append(dict(chunk_id=cid,parent_span=[a,b],text=row['text'],text_sha256=text_hash(row['text']),source_family=row['source_family'],split=row['split']))
                if len(all_ids)!=item['selected_chunks']:raise ValueError('packet selected parent coverage differs')
                packet=dict(title_review=item,source_declared_abstracts=abstracts,missing_abstract_reason=None if abstracts else 'no_bound_abstract_available',
                            selected_examples=selected,all_selected_chunk_ids=all_ids,coordinate_system='frozen_parsed_parent_unicode_characters',abstracts_are_not_expert_relevance_gold=True,
                            review=dict(reviewer=None,expertise=None,decision=None,permitted_decisions=['keep_provisional_block','restore_specific_source_spans','defer'],agricultural_or_veterinary_scope_basis=None,approved_source_spans=[],review_record_reference=None),formal_R1=False)
                out.write(json.dumps(packet,ensure_ascii=False,sort_keys=True)+'\n');counts['parents']+=1;counts['chunks']+=len(all_ids);counts['parents_with_abstract']+=bool(abstracts)
    finally:
        view.close()
        for db in dbs.values():db.close()
    for ref in refs:verify_binding(root,ref)
    report=dict(status='complete',counts=dict(counts),jats_raw_files=len(raw),formal_R1=0,expert_reviews=0,scope='Review packet only. Source abstracts and examples do not certify relevance or support all child claims. No expert identity, restored membership, gold or training grant fabricated.')
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(inputs=refs,outputs=[binding(root,output),binding(root,dest/'report.json')]))
    print(json.dumps(report))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--title-release',required=True);p.add_argument('--run-id',required=True);a=p.parse_args();run(a.root,a.title_release,a.run_id)
