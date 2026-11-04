"""Deduplicate byte-identical notice page content while retaining every URL relation."""
import argparse,json,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest


def canonicalize(page_rows,cue_rows):
    pages={};links={};cues={}
    for row in page_rows:
        pid=row['page_id'];core={k:v for k,v in row.items()if k not in('notice_key','source_url','raw_file','pdf_file')}
        if pid in pages and pages[pid]['content']!=core:raise ValueError('same canonical page ID has different content')
        if digest(row['text'])!=row['text_sha256']:raise ValueError('page transcription hash differs')
        pages.setdefault(pid,dict(page_id=pid,content=core,source_occurrences=[]))
        key=digest([row['notice_key'],pid]);ref=dict(page_occurrence_id=key,notice_key=row['notice_key'],page_id=pid,source_url=row['source_url'],raw_file=row['raw_file'],pdf_file=row['pdf_file'],pdf_page=row['pdf_page'])
        if key in links:raise ValueError('duplicate same-notice/page occurrence')
        links[key]=ref;pages[pid]['source_occurrences'].append(key)
    for row in cue_rows:
        pid=row['page_id'];occ=digest([row['notice_key'],pid])
        if occ not in links:raise ValueError('cue refers to missing notice/page relation')
        text=pages[pid]['content']['text']
        if text[slice(*row['page_text_span'])]!=row['text']or text[slice(*row['cue_span'])]!=row['cue']or digest(text)!=row['page_text_sha256']:raise ValueError('cue original extracted-text window differs')
        key=digest([pid,row['page_text_span'],row['cue_span'],row['cue']]);core={k:v for k,v in row.items()if k not in('notice_key','source_url','raw_file','pdf_file','target_id','item_sha256','review')}
        if key in cues and cues[key]['content']!=core:raise ValueError('canonical cue has different source content')
        cues.setdefault(key,dict(canonical_cue_id=key,content=core,source_occurrences=[],review=dict(reviewer=None,reviewed_at=None,decision=None,basis=None),formal_R4=False))
        if occ in cues[key]['source_occurrences']:raise ValueError('duplicate cue occurrence')
        cues[key]['source_occurrences'].append(occ)
    return pages,links,cues


def run(root,manifest,run_id):
    root=Path(root).resolve();manifest=Path(manifest).resolve();m=json.loads(manifest.read_text());dest=root/'data/processed/hse-notice-canonical'/run_id
    if dest.exists():raise FileExistsError('immutable canonical notice bundle exists')
    refs=[binding(root,p)for p in(manifest,Path(__file__))]+m['inputs']+m['outputs']
    for ref in refs:verify_binding(root,ref)
    byname={Path(ref['path']).name:root/ref['path']for ref in m['outputs']}
    def read(name):
        with byname[name].open()as src:
            for line in src:yield json.loads(line)
    pages,links,cues=canonicalize(read('pages.jsonl'),read('field-cue-review.jsonl'))
    docs=list(read('documents.jsonl'));originals={d['raw_file']['sha256']for d in docs}
    if {r['notice_key']for r in links.values()}!={d['notice_key']for d in docs}:raise ValueError('canonical page/notice coverage differs')
    for d in docs:
        if sum(r['notice_key']==d['notice_key']for r in links.values())!=d['pages']:raise ValueError('notice page count differs')
    for ref in refs:verify_binding(root,ref)
    dest.mkdir(parents=True,exist_ok=False)
    for name,rows in(('pages.jsonl',pages.values()),('notice-page-relations.jsonl',links.values()),('field-cue-review.jsonl',cues.values())):
        with (dest/name).open('x',encoding='utf-8')as out:
            for row in rows:out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    summary=dict(schema_version='hse-byte-identical-page-canonical-v1',status='canonical_candidates_frozen',source_notice_links=len(docs),unique_original_files=len(originals),page_occurrences=len(links),unique_content_pages=len(pages),unique_literal_cues=len(cues),cue_occurrences=sum(len(r['source_occurrences'])for r in cues.values()),formal_R1=0,formal_R4=0,expert_reviewed=0,scope='Byte-identical original/PDF content identity only. All notice-number/product relations retained; no semantic merging, field applicability, dosage/PHI inference or current-use/expert approval.')
    dump(dest/'report.json',summary);dump(dest/'manifest.json',dict(schema_version=summary['schema_version'],inputs=refs,outputs=[binding(root,dest/n)for n in('pages.jsonl','notice-page-relations.jsonl','field-cue-review.jsonl','report.json')],formal_R4_eligible=False));print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',required=True);p.add_argument('--run-id',required=True);a=p.parse_args();run(a.root,a.manifest,a.run_id)
