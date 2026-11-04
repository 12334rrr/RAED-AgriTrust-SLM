"""Verify page/cue provenance and canonical URL relations, without expert approval."""
import argparse,json,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest


def run(root,transcript_manifest,canonical_manifest,output):
    root=Path(root).resolve();paths=list(map(lambda p:Path(p).resolve(),(transcript_manifest,canonical_manifest)));out=Path(output).resolve()
    if out.exists():raise FileExistsError('immutable notice audit exists')
    manifests=[json.loads(p.read_text())for p in paths];refs=[binding(root,p)for p in paths+[Path(__file__)]]
    for m in manifests:refs+=m['inputs']+m['outputs']
    for ref in refs:verify_binding(root,ref)
    def files(m):return {Path(r['path']).name:root/r['path']for r in m['outputs']}
    originals,canon=map(files,manifests)
    def read(path):
        with path.open()as src:return [json.loads(s)for s in src]
    docs=read(originals['documents.jsonl']);pages=read(originals['pages.jsonl']);source_cues=read(originals['field-cue-review.jsonl']);unique_pages=read(canon['pages.jsonl']);links=read(canon['notice-page-relations.jsonl']);cues=read(canon['field-cue-review.jsonl'])
    docmap={d['notice_key']:d for d in docs};pagemap={p['page_id']:p for p in unique_pages};linkmap={r['page_occurrence_id']:r for r in links};source_by_occ={}
    if len(docmap)!=len(docs)or len(pagemap)!=len(unique_pages)or len(linkmap)!=len(links):raise ValueError('nonunique canonical or notice keys')
    for page in pages:
        d=docmap[page['notice_key']];expected=digest([page['raw_file']['sha256'],page['pdf_file']['sha256'],page['pdf_page']]);occ=digest([page['notice_key'],expected])
        if expected!=page['page_id']or occ not in linkmap or occ in source_by_occ:raise ValueError('invalid content/occurrence page identity')
        if d['raw_file']!=page['raw_file']or d['pdf_file']!=page['pdf_file']or d['source_url']!=page['source_url']or page['pdf_coordinate_origin']!=d['pdf_coordinate_origin']:raise ValueError('page belongs to another raw/derived notice edition')
        if page['pdf_coordinate_origin']=='original_pdf'and page['raw_file']!=page['pdf_file']:raise ValueError('derived PDF silently called original')
        if digest(page['text'])!=page['text_sha256']:raise ValueError('page text drift')
        if page['pdf_page']not in range(1,d['pages']+1):raise ValueError('page outside source document')
        core={k:v for k,v in page.items()if k not in('notice_key','source_url','raw_file','pdf_file')}
        if core!=pagemap[expected]['content']or occ not in pagemap[expected]['source_occurrences']:raise ValueError('canonical page content or reverse relation differs')
        for key in('raw_file','pdf_file'):verify_binding(root,page[key])
        source_by_occ[occ]=page
    if set(source_by_occ)!=set(linkmap):raise ValueError('canonical link/page coverage differs')
    cue_expected={}
    for cue in source_cues:
        if digest({k:v for k,v in cue.items()if k!='item_sha256'})!=cue['item_sha256']:raise ValueError('transcription cue target hash differs')
        key=digest([cue['page_id'],cue['page_text_span'],cue['cue_span'],cue['cue']]);occ=digest([cue['notice_key'],cue['page_id']]);page=source_by_occ[occ]
        if page['text'][slice(*cue['page_text_span'])]!=cue['text']or page['text'][slice(*cue['cue_span'])]!=cue['cue']:raise ValueError('cue span does not replay source page text')
        if cue['interpreted_value']is not None or cue['application_dose']is not None or cue['phi_days']is not None or any(v is not None for v in cue['review'].values())or cue['formal_R4']is not False:raise ValueError('unreviewed cue converted into pesticide gold')
        cue_expected.setdefault(key,set()).add(occ)
    if len({r['canonical_cue_id']for r in cues})!=len(cues)or set(cue_expected)!={r['canonical_cue_id']for r in cues}:raise ValueError('canonical cue identity coverage differs')
    for cue in cues:
        if set(cue['source_occurrences'])!=cue_expected[cue['canonical_cue_id']]:raise ValueError('canonical cue lost a notice occurrence')
    for d in docs:
        if sum(p['notice_key']==d['notice_key']for p in pages)!=d['pages']or d['signature_validation']!='not_performed'or d['complete_registered_label']is not False:raise ValueError('source page count or claimed signature/label approval differs')
    for ref in refs:verify_binding(root,ref)
    out.mkdir(parents=True,exist_ok=False);report=dict(schema_version='pesticide-notice-provenance-audit-v1',status='passed',notice_links=len(docs),unique_original_sha256=len({d['raw_file']['sha256']for d in docs}),page_occurrences=len(pages),canonical_pages=len(unique_pages),cue_occurrences=len(source_cues),canonical_cues=len(cues),coordinate_origins=dict(Counter(d['pdf_coordinate_origin']for d in docs)),formal_R1=0,formal_R4=0,expert_reviewed=0,limitation='Full manifest/page/URL/hash/span/canonical relation checks. Text extraction uses the same pypdf engine; this does not independently verify PDF glyph decoding, Word pagination, table semantics, signature validity, current-use conditions or expert correctness.')
    dump(out/'report.json',report);dump(out/'manifest.json',dict(schema_version=report['schema_version'],inputs=refs,report=binding(root,out/'report.json'),formal_qualification_granted=False));print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--transcript-manifest',required=True);p.add_argument('--canonical-manifest',required=True);p.add_argument('--output',required=True);a=p.parse_args();run(a.root,a.transcript_manifest,a.canonical_manifest,a.output)
