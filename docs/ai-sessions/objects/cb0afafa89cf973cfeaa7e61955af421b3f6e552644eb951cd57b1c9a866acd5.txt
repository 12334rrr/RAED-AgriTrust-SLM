"""Freeze page text, PDF text matrices and unjudged cues for public HSE notices.

Run in the already reviewed bundled pypdf runtime. Original signatures, Word
binaries and PDF bytes are untouched; Word-derived PDF coordinates are explicit.
"""
import argparse,importlib.util,json,re,shutil,subprocess,sys,math,os
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust import pesticide_notice as contract
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest,file_hash


def run(root,plan_path,run_id,runtime_binaries,renderer):
    import pypdf
    if pypdf.__version__!='6.10.0':raise ValueError('reviewed pypdf6.10.0 runtime required')
    root=Path(root).resolve();plan_path=Path(plan_path).resolve();binaries=Path(runtime_binaries).resolve();renderer=Path(renderer).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid immutable notice run')
    output=root/'data/processed/hse-notices'/run_id;work=root/'data/interim'/run_id
    if output.exists()or work.exists():raise FileExistsError('immutable notice run already exists')
    plan=json.loads(plan_path.read_text());status_path=root/'data/interim'/plan['run_id']/'_status.json';status=json.loads(status_path.read_text())
    if status['status']!='snapshot_complete'or status['plan_sha256']!=digest(plan)or any(o['state']!='downloaded_verified'for o in status['objects']):raise ValueError('public notice source queue incomplete')
    refs=[binding(root,p)for p in(plan_path,status_path,Path(__file__),Path(contract.__file__))]+plan['source_bindings']
    for ref in refs:verify_binding(root,ref)
    runtime=dict(python=sys.executable,pypdf_version=pypdf.__version__,pypdf_module_sha256=file_hash(Path(pypdf.__file__)),renderer_path=str(renderer),renderer_sha256=file_hash(renderer),binary_directory=str(binaries),note='Existing bundled runtime only; no installation, no source/binary redistribution. Renderer/font layouts not certified identical to original Word pagination.')
    soffice=binaries/'soffice';version=subprocess.run([str(soffice),'--version'],capture_output=True,text=True,timeout=30)
    if version.returncode:raise ValueError('bundled LibreOffice version probe failed')
    runtime.update(libreoffice_version=version.stdout.strip(),soffice_wrapper_sha256=file_hash(soffice))
    spec=importlib.util.spec_from_file_location('bundled_notice_renderer',renderer);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    work.mkdir(parents=True);output.mkdir(parents=True);documents=[];issues=[];counts=Counter();unique=set();pdf_cache={};derived={}
    pages_path=output/'pages.jsonl';cues_path=output/'field-cue-review.jsonl'
    with pages_path.open('x',encoding='utf-8')as pages_out,cues_path.open('x',encoding='utf-8')as cues_out:
        for obj in plan['objects']:
            source=root/obj['path'];raw_ref=binding(root,source);refs.append(raw_ref);observed=next(o for o in status['objects']if o['id']==obj['object_id'])
            if raw_ref['sha256']!=observed['sha256']or raw_ref['bytes']!=observed['bytes']:raise ValueError('raw notice object changed')
            key=obj['object_id'].removeprefix('notice-');source_data=source.read_bytes();unique.add(raw_ref['sha256'])
            dump(work/'_status.json',dict(pid=os.getpid(),status='extracting',active_notice=key,completed=len(documents),quarantined=len(issues),total=len(plan['objects'])))
            try:
                kind=contract.file_kind(source_data);counts[kind]+=1;position_origin='original_pdf'if kind=='pdf'else'derived_pdf_from_original_word'
                if kind=='pdf':pdf=source
                elif raw_ref['sha256']in pdf_cache:pdf=pdf_cache[raw_ref['sha256']]
                else:
                    native=work/('_native-'+key);native.mkdir();doc=native/('_'+key+'.doc');shutil.copyfile(source,doc);pdfdir=output/('derived-'+raw_ref['sha256'][:16]);pdfdir.mkdir()
                    pdf_name,debug=module.convert_to_pdf(str(doc),str(native/'_profile'),str(pdfdir),doc.stem,verbose=False);(native/'_conversion.log').write_text(debug)
                    if not pdf_name:raise ValueError('legacy Word PDF conversion failed; original retained')
                    pdf=Path(pdf_name);pdf_cache[raw_ref['sha256']]=pdf;derived[str(pdf)]=binding(root,pdf)
                pdf_ref=binding(root,pdf);reader=pypdf.PdfReader(pdf)
                if reader.is_encrypted:raise ValueError('encrypted public notice is not processed')
                if not 0<len(reader.pages)<=500:raise ValueError('notice page budget boundary')
                doc_pages=[];characters=0;cue_count=0;page_records=[];cue_records=[]
                for page_no,page in enumerate(reader.pages,1):
                    text=page.extract_text(extraction_mode='layout')or'';characters+=len(text)
                    if characters>2_000_000:raise ValueError('notice text budget boundary')
                    fragments=[]
                    def visit(value,user_matrix,text_matrix,font,font_size):
                        if value:
                            if not all(math.isfinite(float(v))for v in list(user_matrix)+list(text_matrix)+[font_size]):raise ValueError('non-finite PDF source matrix')
                            fragments.append(dict(text=value,user_matrix=list(user_matrix),text_matrix=list(text_matrix),font_size=font_size))
                    page.extract_text(visitor_text=visit)
                    page_id=digest([raw_ref['sha256'],pdf_ref['sha256'],page_no]);record=dict(page_id=page_id,notice_key=key,source_url=obj['url'],raw_file=raw_ref,pdf_file=pdf_ref,pdf_coordinate_origin=position_origin,pdf_page=page_no,pdf_media_box=list(map(float,page.mediabox)),text=text,text_sha256=digest(text),text_coordinate_system='pypdf_layout_extracted_page_unicode_characters',pdf_text_fragments=fragments,fragment_coordinate_system='PDF_user_space_text_matrices_not_bounding_boxes',expert_review_status='none',formal_R4=False)
                    page_records.append(record);doc_pages.append(page_id)
                    for cue in contract.field_cues(text):
                        target=dict(cue,page_id=page_id,notice_key=key,pdf_page=page_no,pdf_coordinate_origin=position_origin,raw_file=raw_ref,pdf_file=pdf_ref,page_text_sha256=digest(text),source_url=obj['url'],review=dict(reviewer=None,reviewed_at=None,decision=None,basis=None),application_dose=None,phi_days=None,formal_R4=False)
                        target['target_id']=digest(target);target['item_sha256']=digest(target);cue_records.append(target);cue_count+=1
                # Publish one complete document at a time. A failing page must
                # not leave orphan transcription/cue rows in the accepted packet.
                for record in page_records:pages_out.write(json.dumps(record,ensure_ascii=False,sort_keys=True,allow_nan=False)+'\n')
                for target in cue_records:cues_out.write(json.dumps(target,ensure_ascii=False,sort_keys=True,allow_nan=False)+'\n')
                counts['pages']+=len(doc_pages);counts['characters']+=characters;counts['cue_review_targets']+=cue_count
                documents.append(dict(notice_key=key,source_url=obj['url'],raw_file=raw_ref,detected_container=kind,pdf_file=pdf_ref,pdf_coordinate_origin=position_origin,pages=len(doc_pages),page_ids=doc_pages,characters=characters,field_cue_targets=cue_count,signature_validation='not_performed',table_alignment_review='pending',rights_scope_review='pending',complete_registered_label=False,current_authorisation_status='not_established',expert_review_status='none',formal_R1=False,formal_R4=False))
                print('transcribed notice',key,kind,len(doc_pages),'pages',flush=True)
            except Exception as exc:
                issues.append(dict(notice_key=key,raw_file=raw_ref,error_type=type(exc).__name__,reason=str(exc)[:500],formal_R4=False));print('quarantined notice',key,type(exc).__name__,flush=True)
    for ref in refs:verify_binding(root,ref)
    def write(name,rows):
        with (output/name).open('x',encoding='utf-8')as dest:
            for row in rows:dest.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    write('documents.jsonl',documents);write('quarantined.jsonl',issues);report=dict(schema_version=contract.VERSION,status='transcription_candidates_frozen'if not issues else'partial_transcription_with_quarantine',source_objects=len(plan['objects']),transcribed_notice_links=len(documents),quarantined_notice_links=len(issues),unique_original_sha256=len(unique),counts=dict(counts),formal_R1=0,formal_R4=0,expert_reviewed=0,signature_validated=0,complete_registered_labels=0,teacher_calls=0,cost=0,limitations=['Exact source/PDF hashes and page extraction are not dose/crop/target/PHI alignment or current-use approval.','Word PDF coordinates/pagination are derived with this renderer; no claim of original Word page identity or validated digital signature.','Cues are unjudged text windows, not application doses, PHI, safety gold, independent QA or qualified knowledge. All named-person/contact data remains controlled local and excluded from any approved export.'])
    dump(output/'report.json',report);dump(output/'manifest.json',dict(schema_version=contract.VERSION,run_id=run_id,inputs=refs,external_runtime=runtime,outputs=[binding(root,p)for p in(pages_path,cues_path,output/'documents.jsonl',output/'quarantined.jsonl',output/'report.json')]+list(derived.values()),formal_R4_eligible=False));dump(work/'_status.json',dict(pid=os.getpid(),status='complete',completed=len(documents),quarantined=len(issues),total=len(plan['objects'])));print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--plan',required=True);p.add_argument('--run-id',required=True);p.add_argument('--runtime-binaries',required=True);p.add_argument('--renderer',required=True);a=p.parse_args();run(a.root,a.plan,a.run_id,a.runtime_binaries,a.renderer)
