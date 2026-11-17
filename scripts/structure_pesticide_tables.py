"""Recover literal HSE table cells from frozen layout text without field inference.

Preserves every original line, Unicode span, header and page occurrence.
Values are transcription candidates; legal validity and safe use remain unreviewed.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,verify_binding,dump
from raed_agritrust.data_pipeline.contract import digest

ROOT=Path(__file__).resolve().parents[1]


def extract(page):
    content=page['content'];text=content['text'];lines=text.splitlines(keepends=True)
    if digest(text)!=content['text_sha256']:raise ValueError('page text changed')
    offset=0;columns=None;headers=[];current=None;result=[]
    def finish():
        nonlocal current
        if current is not None:
            result.append(current);current=None
    for line in lines:
        tokens=[m.start()for m in re.finditer(r'Maximum|Latest time',line)]
        if 'Crops/situations:' in line and len(tokens)>=2:
            finish();columns=[0,*tokens];headers=[]
        elif columns is not None and re.match(r'\s*(Operator protection|Other specific restrictions|Environmental protection|Consumer protection|Advisory)',line,re.I):
            finish();columns=None
        if columns is not None:
            parts=[]
            for i,a in enumerate(columns):
                b=columns[i+1] if i+1<len(columns) else len(line.rstrip('\r\n'))
                segment=line[a:b];surface=segment.strip()
                if surface:
                    start=offset+a+len(segment)-len(segment.lstrip())
                    parts.append(dict(column=i,start=start,end=start+len(surface),quote=surface))
            cells={p['column']:p['quote']for p in parts}
            dose=cells.get(1,'')
            starts_row=bool(cells.get(0)) and bool(re.fullmatch(r'\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?',dose))
            if starts_row:
                finish();current=dict(header_spans=list(headers),cell_spans=list(parts),start=offset,end=offset+len(line))
            elif current is not None:
                if line.strip():current['cell_spans'].extend(parts);current['end']=offset+len(line)
            else:headers.extend(parts)
        offset+=len(line)
    finish()
    for row in result:
        grouped={}
        for cell in row['cell_spans']:
            if text[cell['start']:cell['end']]!=cell['quote']:raise ValueError('cell span differs')
            grouped.setdefault(str(cell['column']),[]).append(cell['quote'])
        row['literal_columns']={k:' '.join(v)for k,v in grouped.items()}
        row['row_quote']=text[row['start']:row['end']]
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);a=p.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}',a.run_id):p.error('invalid run ID')
    pointer=ROOT/'data/manifests/active-pesticide-evidence.json'
    active=json.loads(pointer.read_text());ref=active['notice_canonical_manifest'];verify_binding(ROOT,ref)
    manifest=json.loads((ROOT/ref['path']).read_text())
    source=next(r for r in manifest['outputs'] if r['path'].endswith('/pages.jsonl'));verify_binding(ROOT,source)
    out=ROOT/'data/processed/pesticide-tables'/a.run_id;out.mkdir(parents=True,exist_ok=False)
    counts=Counter()
    with (out/'table-rows.jsonl').open('w') as rows,(out/'pages-needing-layout-review.jsonl').open('w') as pending:
        for line in (ROOT/source['path']).open():
            page=json.loads(line);counts['pages_scanned']+=1
            found=extract(page)
            if found:counts['pages_with_literal_rows']+=1
            elif 'dose' in page['content']['text'].lower() and 'maximum' in page['content']['text'].lower():
                pending.write(json.dumps(dict(page_id=page['page_id'],reason='layout_or_non_numeric_dose_requires_review'))+'\n')
                counts['pages_needing_layout_review']+=1
            for row in found:
                item=dict(page_id=page['page_id'],page_text_sha256=page['content']['text_sha256'],
                    source_occurrences=page['source_occurrences'],pdf_page=page['content']['pdf_page'],
                    transcription=row,semantic_review=None,validity_review=None,formal_R4_eligible=False,
                    role='literal_table_transcription_candidate')
                item['row_id']=digest(item)
                rows.write(json.dumps(item,ensure_ascii=False)+'\n');counts['literal_rows']+=1
    for r in [ref,source]:verify_binding(ROOT,r)
    dump(out/'report.json',dict(counts=counts,formal_R4_items=0,scope='literal columns only; header and footnotes require review; no dose recommendation'))
    dump(out/'manifest.json',dict(version='pesticide-literal-table-v1',inputs=[binding(ROOT,pointer),ref,source,binding(ROOT,Path(__file__))],
          outputs=[binding(ROOT,p)for p in sorted(out.iterdir())]))
    print(json.dumps(dict(counts=counts)))


if __name__=='__main__':main()
