"""Independently replay HSE HTML field spans and pending purpose gates."""
import argparse,json,re,sys
from collections import Counter
from pathlib import Path
from html import unescape
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.govuk_content import html_text
from raed_agritrust import sources


def run(root,manifest,output):
    root=Path(root).resolve();manifest=Path(manifest).resolve();output=Path(output).resolve()
    if output.exists():raise FileExistsError('immutable HSE audit exists')
    m=json.loads(manifest.read_text());refs=[binding(root,p)for p in(manifest,Path(__file__),Path(sources.__file__))]+m['inputs']+m['outputs']
    for ref in refs:verify_binding(root,ref)
    paths={Path(ref['path']).name:root/ref['path']for ref in m['outputs']};read=lambda name:[json.loads(s)for s in paths[name].read_text().splitlines()]
    rows=read('products.jsonl');targets=read('field-review.jsonl');notices=read('notice-discovery.jsonl');ledgers=read('source-purpose-review.jsonl');report=json.loads(paths['report.json'].read_text());field_count=0;observed={};relations=[]
    for row in rows:
        verify_binding(root,row['raw_file']);body=(root/row['raw_file']['path']).read_bytes();enc=row['fields']['product_name']['encoding'];text=body.decode(enc,errors='strict')
        # Separate scalar regex over source rows; does not call the producer's
        # HTML tree parser or reuse its parsed label/cell positions.
        matches=list(re.finditer(r'<tr\b[^>]*>\s*<td\b[^>]*>(.*?)</td>\s*<td\b[^>]*>(.*?)</td>\s*</tr>',text,re.I|re.S))
        pairs={(hit.span(1),hit.span(2)):hit for hit in matches}
        for name,evidence in row['fields'].items():
            key=(tuple(evidence['label_evidence']['source_span']),tuple(evidence['source_span']))
            if key not in pairs:raise ValueError('field does not bind the same original table row')
            for e in(evidence,evidence['label_evidence']):
                if text[slice(*e['source_span'])]!=e['raw_surface']:raise ValueError('original HTML character coordinates changed')
                if ' '.join(html_text(e['raw_surface']).split())!=e['value']:raise ValueError('independent original text extraction differs')
            field_count+=1
        if row['source_sha256']!=row['raw_file']['sha256']or row['split']!='test'or row['complete_label']is not False or row['field_application_dose']is not None or row['phi_days']is not None or row['current_authorisation_status']!='not_established':raise ValueError('registry metadata promoted to usable pesticide label')
        observed[row['product_id']]=row
        relations.extend((n['document_id'],n['notice_number'],row['product_id'])for n in row['notices'])
    target_ids=set()
    for target in targets:
        if target['target_id']in target_ids or digest({k:v for k,v in target.items()if k!='item_sha256'})!=target['item_sha256']:raise ValueError('duplicate or changed field review target')
        target_ids.add(target['target_id']);row=observed[target['product_id']]
        if target['evidence']!=row['fields'][target['field']]or target['raw_file']!=row['raw_file']or any(v is not None for v in target['review'].values()):raise ValueError('field target changed or prelabelled')
    if len(targets)!=field_count:raise ValueError('field review coverage differs')
    back=[]
    for notice in notices:
        if len(notice['linked_products'])!=len(notice['source_bindings']):raise ValueError('notice source coverage differs')
        back.extend((notice['document_id'],notice['notice_number'],p)for p in notice['linked_products'])
    if Counter(back)!=Counter(relations):raise ValueError('compound notice identity or reverse relation lost')
    for ledger in ledgers:
        if [i for i in sources.validate_record(ledger)if i.severity=='error']:raise ValueError('invalid pending source ledger')
        for purpose in sources.PURPOSES:
            issue=sources.gate(ledger,purpose)
            if issue is None or ledger['purpose_gate_results'][purpose]['eligible']is not False:raise ValueError('pending HSE source gate was bypassed')
    if len(rows)!=report['parsed_register_pages']or len(targets)!=report['field_review_targets']or len(notices)!=report['public_notice_documents_discovered']:raise ValueError('candidate report counts differ')
    for ref in refs:verify_binding(root,ref)
    output.mkdir(parents=True,exist_ok=False);result=dict(schema_version='hse-register-independent-span-audit-v1',status='passed',products_checked=len(rows),original_field_pairs_checked=field_count,review_targets_checked=len(targets),compound_notice_links_checked=len(relations),pending_purpose_gates_checked=len(ledgers)*len(sources.PURPOSES),formal_R1=0,formal_R4=0,limitation='Original HTML/table/text/identity/purpose checks only, not registered-label completeness, current legal use, agricultural appropriateness, independent expert gold or semantic duplicate calibration.')
    dump(output/'report.json',result);dump(output/'manifest.json',dict(schema_version=result['schema_version'],inputs=refs,report=binding(root,output/'report.json'),formal_qualification_granted=False));print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',required=True);p.add_argument('--output',required=True);a=p.parse_args();run(a.root,a.manifest,a.output)
