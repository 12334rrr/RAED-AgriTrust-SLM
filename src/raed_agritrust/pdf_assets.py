"""Optional isolated PDF text/position extraction; not a PDF layout approval.

Page text and each text visitor fragment are preserved without normalization.
Text/CTM matrices are source operator values, not asserted word bounding boxes.
No JavaScript, embedded attachments, remote links, forms or OCR is executed.
"""
import json
import math
from pathlib import Path

from .data_pipeline.contract import digest,file_hash,text_hash
from .data_pipeline.inventory import atomic_json,now

VERSION='pdf-page-visitor-v2'


def matrix(values):
    if len(values)!=6:raise ValueError('PDF text matrix must contain six values')
    result=[float(v) for v in values]
    if not all(math.isfinite(v) for v in result):raise ValueError('nonfinite PDF text matrix')
    return result


def extract(path,output,*,expected_sha256,required_version='6.10.0',max_pages=2000,
            stream_max=16*2**20,total_text_max=16*2**20):
    import pypdf
    import pypdf.filters as filters
    if pypdf.__version__!=required_version:raise ValueError('PDF extractor version mismatch')
    path,output=Path(path),Path(output)
    if output.exists():raise FileExistsError('PDF extraction is immutable')
    if path.stat().st_size>64*2**20 or file_hash(path)!=expected_sha256:
        raise ValueError('PDF source byte budget or hash mismatch')
    output.mkdir(parents=True)
    for name in ('MAX_DECLARED_STREAM_LENGTH','MAX_ARRAY_BASED_STREAM_OUTPUT_LENGTH','JBIG2_MAX_OUTPUT_LENGTH',
                 'LZW_MAX_OUTPUT_LENGTH','RUN_LENGTH_MAX_OUTPUT_LENGTH','ZLIB_MAX_OUTPUT_LENGTH'):
        if not hasattr(filters,name):raise ValueError('required PDF decompression safety limit missing')
        setattr(filters,name,stream_max)
    package=Path(pypdf.__file__).parent
    modules={str(p.relative_to(package)):file_hash(p) for p in sorted(package.rglob('*.py'))}
    reader=pypdf.PdfReader(str(path),strict=True)
    if reader.is_encrypted:raise ValueError('encrypted PDF requires a different explicitly authorized workflow')
    if not 1<=len(reader.pages)<=max_pages:raise ValueError('PDF page count outside budget')
    try:labels=reader.page_labels
    except (ValueError,KeyError):labels=[None]*len(reader.pages)
    count=0;fragments_total=0;exact=0;empty=[];nul=0;page_files=[]
    with (output/'pages.jsonl').open('w',encoding='utf-8',newline='\n') as pages:
        for number,page in enumerate(reader.pages,1):
            contents=page.get_contents()
            if contents is not None and len(contents.get_data())>stream_max:
                raise ValueError('uncompressed PDF page content exceeds budget')
            fragments=[];offset=0
            def visit(text,cm,tm,font,size):
                nonlocal offset,fragments_total
                if not text:return
                fragments_total+=1
                if fragments_total>200000 or offset+len(text)>2**20:raise ValueError('PDF fragment/text budget exceeded')
                fragments.append(dict(char_start=offset,char_end=offset+len(text),text=text,
                    user_matrix=matrix(cm),text_matrix=matrix(tm),font_size=float(size),
                    base_font=str(font.get('/BaseFont')) if font else None))
                offset+=len(text)
            text=(page.extract_text(visitor_text=visit) or '') if contents is not None else ''
            fragment_text=''.join(f['text'] for f in fragments)
            layout=(page.extract_text(extraction_mode='layout') or '') if contents is not None else ''
            count+=len(text)
            if count>total_text_max or len(layout)>2**20:raise ValueError('PDF total text/layout budget exceeded')
            if not text.strip():empty.append(number)
            nul+=text.count('\x00')
            aligned=fragment_text==text;exact+=int(aligned)
            page_id=digest([expected_sha256,VERSION,number,text_hash(text)])
            record=dict(schema_version='pdf-source-page-v1',page_id=page_id,source_sha256=expected_sha256,
                parser_version=VERSION,pypdf_version=required_version,page_number=number,
                source_page_index_zero_based=number-1,page_label=labels[number-1],text=text,text_sha256=text_hash(text),
                layout_text=layout,visitor_text=fragment_text,fragments=fragments,
                content_stream_absent=contents is None,
                fragment_mapping_exact=aligned,coordinate_system='page_extracted_text_unicode_half_open',
                matrix_scope='Raw PDF text and user matrices; not verified word bounding boxes',
                table_structure='not_validated',ocr='not_run',consultation_eligible=False,formal_R1=0)
            for f in fragments:
                if fragment_text[f['char_start']:f['char_end']]!=f['text']:raise ValueError('PDF fragment offset mismatch')
            pages.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n')
            page_files.append((page_id,text_hash(text)))
    if file_hash(path)!=expected_sha256:raise ValueError('PDF source changed during extraction')
    result=dict(schema_version='pdf-extraction-v1',status='parsed_quarantined',at=now(),source_path=str(path),
        source_sha256=expected_sha256,pages=len(reader.pages),characters=count,fragments=fragments_total,
        exact_fragment_mapping_pages=exact,empty_or_scan_candidate_pages=empty,nul_characters=nul,
        parser_version=VERSION,pypdf_version=required_version,pypdf_modules_sha256=digest(modules),
        pages_sha256=file_hash(output/'pages.jsonl'),page_ids_sha256=digest(page_files),
        geometry='operator_matrices_only_uncalibrated',tables='not_validated',ocr='not_run',
        index=0,train=0,formal_R1=0,formal_R3=0,formal_R4=0)
    atomic_json(output/'extraction.json',result)
    return result
