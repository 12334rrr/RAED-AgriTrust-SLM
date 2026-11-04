"""Freeze source-bound HSE register review packets and public notice discovery."""
import argparse,json,re,sys
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust import hse_register,sources
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import now


def notice_identity(notice):
    return notice['document_id']+'-'+notice['notice_number']


def build(root,plan_path,run_id):
    root=Path(root).resolve();plan_path=Path(plan_path).resolve();plan=json.loads(plan_path.read_text())
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid immutable release ID')
    dest=root/'data/processed/hse-register'/run_id
    if dest.exists():raise FileExistsError('immutable HSE evidence release exists')
    status_path=root/'data/interim'/plan['run_id']/'_status.json';status=json.loads(status_path.read_text())
    if status['plan_sha256']!=digest(plan)or status['status']!='snapshot_complete'or any(o['state']!='downloaded_verified'for o in status['objects']):raise ValueError('HSE acquisition is not a complete frozen input')
    refs=[binding(root,p)for p in(plan_path,status_path,Path(__file__),Path(hse_register.__file__))]+plan['source_bindings']
    rows=[];quarantine=[];notices={};counts=Counter();territories=Counter();families=set();mapps=set();seen=set();targets=[];ledgers=[]
    for spec in plan['objects']:
        path=root/spec['path'];ref=binding(root,path);refs.append(ref)
        observed=next(o for o in status['objects']if o['id']==spec['object_id'])
        if ref['sha256']!=observed['sha256']or ref['bytes']!=observed['bytes']:raise ValueError('raw HSE object drift')
        try:row=hse_register.parse_product(path.read_bytes(),spec['url'])
        except (ValueError,UnicodeError)as exc:quarantine.append(dict(raw=ref,url=spec['url'],reason=str(exc),formal_R1=False,formal_R4=False));continue
        if row['product_id']in seen:raise ValueError('duplicate source product ID')
        seen.add(row['product_id']);row['raw_file']=ref;row['retrieval_observation']=dict(at=status['at'],queue_run=plan['run_id'],not_current_use_approval=True)
        row['rights']={k:('yes'if k=='download'else'unknown')for k in sources.PURPOSES};row['rights_status']='pending_document_scope_and_reuse_review';row['quality_status']='pending_agricultural_and_label_review'
        rows.append(row);families.add(row['source_family']);mapps.add(row['mapp_number']);territories[row['fields']['territory']['value']]+=1
        counts['source_fields']+=len(row['fields']);counts['listed_expiry_placeholders']+=row['listed_expiry_state']=='extension_placeholder_not_terminal_date';counts['pages_with_non_table_markup_warnings']+=bool(row['non_table_structure_warnings']);counts['missing_field_application_dose']+=row['field_application_dose']is None;counts['missing_phi_days']+=row['phi_days']is None
        for name,evidence in row['fields'].items():
            target=dict(target_id=digest([row['source_sha256'],name,evidence['source_span']]),product_id=row['product_id'],mapp_number=row['mapp_number'],source_family=row['source_family'],split='test',raw_file=ref,source_url=row['source_url'],field=name,evidence=evidence,expert_review_status='none',formal_R4=False,review=dict(reviewer=None,reviewed_at=None,decision=None,basis=None,corrected_candidate=None))
            target['item_sha256']=digest(target);targets.append(target)
        for notice in row['notices']:
            identity=notice_identity(notice)
            entry=notices.setdefault(identity,dict(notice_key=identity,document_id=notice['document_id'],notice_number=notice['notice_number'],url=notice['url'],linked_products=[],linked_mapps=[],source_bindings=[],artifact_kind='public_regulatory_notice_discovery_not_label_gold',downloaded=False,parsed=False,expert_review_status='none',formal_R4=False))
            if (entry['notice_number'],entry['url'])!=(notice['notice_number'],notice['url']):raise ValueError('conflicting public notice identity')
            entry['linked_products'].append(row['product_id']);entry['linked_mapps'].append(row['mapp_number']);entry['source_bindings'].append(dict(raw_file=ref,link_evidence=notice['link_evidence']))
        ledger=dict(source_id='hse-register-'+row['product_id']+'-'+row['source_sha256'][:12],status='rights_review',canonical_url=row['source_url'],rights=row['rights'],permission_evidence_ref='Public product search and Crown reuse policy snapshots bound in acquisition source_bindings; only ordinary public download observed. Reuse scope still pending.',contains_personal_data=True,retention_rule='Conservative possible personal/contact material: controlled local research archive only; no external teacher or public export; necessity review within90days and deletion subject to frozen evidence dependencies.',reviewer='automated-source-observation-not-domain-expert',reviewed_at=status['at'],source_snapshot=ref,purpose_gate_results={})
        errors=[i for i in sources.validate_record(ledger)if i.severity=='error']
        if errors:raise ValueError('invalid controlled pending source record')
        for purpose in sources.PURPOSES:
            issue=sources.gate(ledger,purpose);ledger['purpose_gate_results'][purpose]=dict(eligible=issue is None,reasons=[]if issue is None else[issue.code])
            if issue is None:raise ValueError('pending HSE source improperly granted a purpose')
        ledgers.append(ledger)
    for ref in refs:verify_binding(root,ref)
    dest.mkdir(parents=True,exist_ok=False)
    def write(name,values):
        with (dest/name).open('x',encoding='utf-8')as out:
            for row in values:out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    write('products.jsonl',rows);write('quarantined-pages.jsonl',quarantine);write('field-review.jsonl',targets);write('notice-discovery.jsonl',notices.values());write('source-purpose-review.jsonl',ledgers)
    report=dict(schema_version=hse_register.VERSION,status='source_candidates_frozen'if not quarantine else'partial_parse_candidates_with_quarantine',acquisition_objects=len(plan['objects']),parsed_register_pages=len(rows),quarantined_pages=len(quarantine),unique_mapp_numbers=len(mapps),conservative_product_name_families=len(families),source_fields=counts['source_fields'],field_review_targets=len(targets),public_notice_documents_discovered=len(notices),notice_link_occurrences=sum(len(r['notices'])for r in rows),territories=dict(territories),counts=dict(counts),formal_R1=0,formal_R4=0,complete_approved_labels=0,new_expert_reviews=0,teacher_calls=0,cost=0,scope='One archived professional wheat result page; not all products/crops or a current authorisation certification. Registry actives/concentrations, crop mentions and dates are review metadata, not field doses/PHI/complete labels. Notice editions, replacements and territory conditions remain unresolved.')
    dump(dest/'report.json',report);dump(dest/'manifest.json',dict(schema_version=hse_register.VERSION,run_id=run_id,inputs=refs,outputs=[binding(root,dest/n)for n in('products.jsonl','quarantined-pages.jsonl','field-review.jsonl','notice-discovery.jsonl','source-purpose-review.jsonl','report.json')],source_families=sorted(families),source_split='test',index_rights_approved=False,quality_approved=False,formal_R4_eligible=False));print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--plan',required=True);p.add_argument('--run-id',required=True);a=p.parse_args();build(a.root,a.plan,a.run_id)
