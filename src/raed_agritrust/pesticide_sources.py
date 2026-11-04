"""Read-only, version-bound pesticide source review metadata; no use advice."""
import json,re
from pathlib import Path
from .data_completion import binding,verify_binding
from .data_pipeline.contract import digest


def current(root,product='',notice='',page=1,expected_view=''):
    root=Path(root).resolve();pointer=root/'data/manifests/active-pesticide-evidence.json'
    if not pointer.exists():return dict(status='not_ready',message='农药原件与字段复核包尚未发布。')
    p=json.loads(pointer.read_text());manifests={};verified={}
    if p.get('schema_version')!='active-pesticide-source-evidence-v1'or p.get('formal_R1')is not False or p.get('formal_R4')is not False:raise ValueError('invalid candidate-only pesticide pointer')
    def check(ref):
        prior=verified.get(ref['path'])
        if prior is not None and prior!=ref:raise ValueError('conflicting pesticide source reference')
        if prior is None:verify_binding(root,ref);verified[ref['path']]=ref
    for key in('register_manifest','register_audit_manifest','notice_manifest','notice_canonical_manifest','notice_audit_manifest','source_review_manifest','source_review_results_manifest'):
        check(p[key]);m=json.loads((root/p[key]['path']).read_text());manifests[key]=m
        for ref in m.get('inputs',[])+m.get('outputs',[]):check(ref)
        for field in('report','review_packet','results'):
            if isinstance(m.get(field),dict):check(m[field])
    view=digest({key:p[key]for key in p if key.endswith('_manifest')})
    def output(m,name):return root/next(ref['path']for ref in m['outputs']if ref['path'].endswith('/'+name))
    def report(m):return json.loads((root/m['report']['path']).read_text())if 'report'in m else json.loads(output(m,'report.json').read_text())
    register=report(manifests['register_manifest']);canonical=report(manifests['notice_canonical_manifest']);audit=report(manifests['register_audit_manifest']);notice_audit=report(manifests['notice_audit_manifest'])
    if audit['status']!='passed'or notice_audit['status']!='passed':raise ValueError('pesticide source audit is not passed')
    review=report(manifests['source_review_manifest']);reviewed=manifests['source_review_results_manifest']['reviewed']
    result=dict(status='ready',view_sha256=view,scope='pesticide_source_review_not_r4_gold',counts=dict(register_pages=register['parsed_register_pages'],unique_mapp_numbers=register['unique_mapp_numbers'],product_name_families=register['conservative_product_name_families'],register_fields=register['field_review_targets'],notice_links=canonical['source_notice_links'],unique_original_notices=canonical['unique_original_files'],unique_content_pages=canonical['unique_content_pages'],unique_literal_cues=canonical['unique_literal_cues'],source_review_targets=review['targets'],source_expert_reviewed=reviewed),formal_R1=0,formal_R4=0,complete_approved_labels=0,message='原件与待审字段，含历史授权、修订和撤回；不是当前施药建议或R4金标。登记成分浓度不作田间剂量，来源字段复核不等于题目/安全验收。')
    if product or notice:
        if expected_view!=view:raise ValueError('pesticide source review version changed or absent')
        if product and notice:raise ValueError('select one source detail')
    if product:
        if not re.fullmatch('[0-9]{1,8}',product):raise ValueError('invalid product source ID')
        with output(manifests['register_manifest'],'products.jsonl').open()as src:
            row=next((r for r in map(json.loads,src)if r['product_id']==product),None)
        if row is None:raise ValueError('unknown product source ID')
        check(row['raw_file']);body=(root/row['raw_file']['path']).read_bytes();text=body.decode(row['fields']['product_name']['encoding'])
        for field in row['fields'].values():
            if text[slice(*field['source_span'])]!=field['raw_surface']:raise ValueError('source field original span changed')
        result['record']=row
    elif notice:
        if not re.fullmatch('[0-9]{1,8}-[0-9]{8}',notice)or type(page)is not int or not 1<=page<=500:raise ValueError('invalid notice/page')
        with output(manifests['notice_canonical_manifest'],'notice-page-relations.jsonl').open()as src:relation=next((r for r in map(json.loads,src)if r['notice_key']==notice and r['pdf_page']==page),None)
        if relation is None:raise ValueError('notice/page outside frozen source bundle')
        with output(manifests['notice_canonical_manifest'],'pages.jsonl').open()as src:record=next(r for r in map(json.loads,src)if r['page_id']==relation['page_id'])
        check(relation['raw_file']);check(relation['pdf_file']);result.update(relation=relation,page=record)
    return result
