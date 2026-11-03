"""Hash-bound NY/T2874-2025 ADI grid recovery; not a pesticide use label.

Optional pypdf is imported only in the isolated extraction runtime. Grid/glyph
surfaces and image hashes remain the evidence; parsed numbers are candidates.
"""
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from .data_pipeline.contract import file_hash, seal

VERSION='nyt2874-2025-grid-v2'
# Verified against rendered pages: these ToUnicode entries encode printed dash/dot.
TRANSLATION={ord('Ｇ'):'-',ord('\U001001b0'):'.',**{ord(chr(0xff10+i)):str(i) for i in range(10)}}


def normalized(surface):
    return re.sub(r'\s+','',surface.translate(TRANSLATION))


def unique_lines(values,tolerance=.8):
    result=[]
    for v in sorted(values):
        if not result or v-result[-1]>tolerance:result.append(v)
    return result


def point(x,y,cm):
    return x*cm[0]+y*cm[2]+cm[4], x*cm[1]+y*cm[3]+cm[5]


def recover_page(page,number):
    segments=[];glyphs=[];images=[];last=None
    def operand(op,args,cm,tm):
        nonlocal last
        if op==b'm':last=point(float(args[0]),float(args[1]),cm)
        elif op==b'l' and last is not None:
            end=point(float(args[0]),float(args[1]),cm);segments.append((last,end));last=end
        elif op==b'Do':
            obj=page['/Resources']['/XObject'][args[0]].get_object()
            corners=[point(x,y,cm) for x,y in ((0,0),(0,1),(1,0),(1,1))]
            if obj.get('/Subtype')!='/Image':raise ValueError('unreviewed form XObject')
            images.append(dict(x=min(p[0] for p in corners),y=min(p[1] for p in corners),
                               bbox=[min(p[0] for p in corners),min(p[1] for p in corners),max(p[0] for p in corners),max(p[1] for p in corners)],
                               image_sha256=hashlib.sha256(obj.get_data()).hexdigest(),width=obj.get('/Width'),height=obj.get('/Height')))
    def visitor(text,cm,tm,font,size):
        if text.strip():
            if cm[0:4]!=[1,0,0,1]:raise ValueError('unreviewed rotated/scaled text')
            glyphs.append(dict(x=cm[4],y=cm[5],text=text.strip(),font=str(font.get('/BaseFont'))))
    page.extract_text(visitor_text=visitor,visitor_operand_before=operand)
    xs=unique_lines([a[0] for a,b in segments if abs(a[0]-b[0])<.01 and abs(a[1]-b[1])>5])
    ys=unique_lines([a[1] for a,b in segments if abs(a[1]-b[1])<.01 and abs(a[0]-b[0])>20])
    if len(xs)!=6 or len(ys)<3:raise ValueError('unexpected five-column grid')
    cells={};cell_images={}
    for values,table in ((glyphs,cells),(images,cell_images)):
        for g in values:
            col=bisect_right(xs,g['x'])-1;row=bisect_right(ys,g['y'])-1
            if 0<=col<5 and 0<=row<len(ys)-1:table.setdefault((row,col),[]).append(g)
    rows=[]
    for ri in range(len(ys)-2,-1,-1):
        fields=[];evidence=[];has_images=False
        for col in range(5):
            gs=sorted(cells.get((ri,col),[]),key=lambda g:g['x'])
            ims=cell_images.get((ri,col),[]);has_images|=bool(ims)
            # Letter descenders change the glyph origin by ~0.5pt, not reading order.
            if gs and max(g['y'] for g in gs)-min(g['y'] for g in gs)>2:raise ValueError('multiline cell requires explicit handling')
            fields.append(normalized(''.join(g['text'] for g in gs)))
            evidence.append(dict(pdf_page=number,bbox=[xs[col],ys[ri],xs[col+1],ys[ri+1]],coordinate_system='pdf_points_bottom_left',glyphs=gs,images=ims))
        if fields[0]=='序号':continue
        if not any(fields):continue
        if not fields[0].isdigit():raise ValueError('table row without sequence')
        seq=int(fields[0])
        if not re.fullmatch(r'\d+(?:\.\d+)?',fields[3]):raise ValueError('missing/ambiguous ADI numeric cell')
        if not fields[2]:raise ValueError('missing English label')
        if any(e['images'] for e in (evidence[0],evidence[2],evidence[3],evidence[4])):raise ValueError('unreviewed numeric/English image glyph')
        rows.append(dict(seq=seq,name_cn=fields[1] if not has_images else None,name_cn_text_only=fields[1],name_en_compact=fields[2],
                         adi_mg_kg_bw=fields[3],adi_note=fields[4],unit='mg/kg bw',standard='NY/T 2874-2025',
                         cells=evidence,review_status='pending_image_character_review' if has_images else 'pending_numeric_visual_review',
                         permitted_use='ADI_reference_candidate_only',field_dose_eligible=False,formal_R1=False,schema_version=VERSION))
    return rows


def recover(pdf,output,expected_sha):
    import pypdf
    if pypdf.__version__!='6.10.0':raise ValueError('requires reviewed pypdf 6.10.0 runtime')
    pdf=Path(pdf);output=Path(output)
    if file_hash(pdf)!=expected_sha:raise ValueError('PDF hash changed')
    output.mkdir(parents=True,exist_ok=False)
    reader=pypdf.PdfReader(pdf)
    if len(reader.pages)!=17:raise ValueError('unexpected PDF edition')
    rows=[]
    for n in range(4,18):rows.extend(recover_page(reader.pages[n-1],n))
    if [r['seq'] for r in rows]!=list(range(1,655)):raise ValueError('nonconsecutive/missing/duplicate source rows')
    for row in rows:row['source_pdf_sha256']=expected_sha;seal(row)
    if file_hash(pdf)!=expected_sha:raise ValueError('PDF changed during recovery')
    dest=output/'adi_candidates.jsonl'
    with dest.open('w') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    report=dict(schema_version=VERSION,rows=len(rows),by_review_status=dict(Counter(r['review_status'] for r in rows)),
                pdf_sha256=expected_sha,rows_sha256=file_hash(dest),formal_R1=0,field_dose_records=0,
                limitation='Geometry and glyph recovery, not expert numeric verification. Image characters unresolved. English labels compacted without inferred word spaces. ADI is not field dosage or PHI.')
    (output/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report
