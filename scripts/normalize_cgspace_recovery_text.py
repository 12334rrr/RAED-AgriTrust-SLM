"""Consume verified TEXT derivatives and join their real PDF/page evidence.

Repository text is a quarantined derivative, not a layout-faithful PDF or a
new independently counted knowledge source.
"""
import argparse,json,sys
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.contract import file_hash,normalize,digest,text_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.auto_release.agris_metadata import local


def whitespace_key(text):return ' '.join(normalize(text).split())


def run(config,run_id):
    cfg=json.loads(config.read_text());bindings={str(config.relative_to(ROOT)):file_hash(config)};assets={};pdfs=defaultdict(list);directory=ROOT/'data/interim'/run_id;destination=ROOT/'data/quarantine/cgspace'/run_id
    with lease(directory/'_worker.lock'):
        if destination.exists() or (ROOT/'data/manifests'/run_id).exists():raise FileExistsError('immutable TEXT/PDF view exists')
        for ref in cfg['asset_queues']:
            for path in [ref['plan'],ref['status']]:bindings[path]=file_hash(local(ROOT,path))
            plan=json.loads(local(ROOT,ref['plan']).read_text());status=json.loads(local(ROOT,ref['status']).read_text());verified={o['id']:o for o in status['objects'] if o['state']=='downloaded_verified'}
            for obj in plan['objects']:
                if obj['object_id'] not in verified:continue
                sha=verified[obj['object_id']]['sha256'];path=local(ROOT,obj['path'])
                if file_hash(path)!=sha:raise ValueError('verified recovery asset changed')
                if obj['object_id'] in assets:raise ValueError('recovery inputs overlap in asset identity')
                assets[obj['object_id']]=(obj,sha)
        for ref in cfg['pdf_manifests']:
            path=local(ROOT,ref);bindings[ref]=file_hash(path)
            for key,pdf in json.loads(path.read_text())['records'].items():
                if key not in assets or pdf['source_sha256']!=assets[key][1]:raise ValueError('PDF extraction is not bound to verified recovery original')
                pages=local(ROOT,pdf['output'])/'pages.jsonl'
                if file_hash(pages)!=pdf['pages_sha256']:raise ValueError('PDF page evidence changed')
                pdfs[pdf['item_uuid']].append(pdf)
        output=directory/'_fulltext.jsonl';records=characters=with_pdf=aligned_pages=0
        with output.open('w') as writer:
            for key,(obj,sha) in assets.items():
                if obj['format']!='utf8-text':continue
                text=local(ROOT,obj['path']).read_text(encoding='utf-8-sig');flat=whitespace_key(text);meta_ref=obj['rights_evidence_refs'][0];meta=local(ROOT,meta_ref);bindings[meta_ref]=file_hash(meta);item=json.loads(meta.read_text())
                if item['uuid']!=obj['item_uuid'] or [r['value'] for r in item['metadata'].get('dcterms.license',[])]!=['CC-BY-4.0']:raise ValueError('TEXT item metadata identity/license selection changed')
                links=[]
                for pdf in pdfs[obj['item_uuid']]:
                    matched=[];nonempty=0
                    for line in (local(ROOT,pdf['output'])/'pages.jsonl').open():
                        page=json.loads(line);value=whitespace_key(page['text'])
                        if len(value)<40:continue
                        nonempty+=1
                        if value in flat:matched.append(dict(page_id=page['page_id'],page_number=page['page_number'],text_sha256=page['text_sha256']))
                    links.append(dict(source_path=pdf['source_path'],source_sha256=pdf['source_sha256'],pages_path=pdf['output']+'/pages.jsonl',pages_sha256=pdf['pages_sha256'],eligible_nonempty_pages=nonempty,whitespace_normalized_page_inclusions=len(matched),matched_pages=matched))
                    aligned_pages+=len(matched)
                record=dict(schema_version='cgspace-recovery-text-pdf-v1',record_id=digest([obj['item_uuid'],key,sha]),item_uuid=obj['item_uuid'],text_asset_uuid=key,text_path=obj['path'],text_file_sha256=sha,text_sha256=text_hash(text),text=text,title=item['name'],source_metadata_ref=meta_ref,source_metadata_sha256=file_hash(meta),pdf_evidence=links,rights=obj['rights'],license_scope='Item selection CC BY4; derivative/layout/third-party scope and downstream purposes not approved',role='repository_fulltext_derivative_quarantined',formal_R1=0,human_review_performed=False)
                writer.write(json.dumps(record,ensure_ascii=False)+'\n');records+=1;characters+=len(text);with_pdf+=bool(links)
        for path,sha in bindings.items():
            if file_hash(local(ROOT,path))!=sha:raise ValueError('recovery input changed during normalization')
        destination.mkdir(parents=True);output.rename(destination/'fulltext.jsonl')
        result=dict(schema_version='cgspace-fulltext-consumption-v1',at=now(),run_id=run_id,status='partial_normalized_quarantined',fulltext_records=records,characters=characters,verified_assets=len(assets),expected_assets=len(assets),associated_pdf_originals=sum(len(v) for v in pdfs.values()),text_records_with_pdf=with_pdf,whitespace_normalized_page_inclusions=aligned_pages,fulltext_path=str((destination/'fulltext.jsonl').relative_to(ROOT)),fulltext_sha256=file_hash(destination/'fulltext.jsonl'),bindings=bindings,formal_R1=0,formal_R3=0,formal_R4=0,train=0,scope=f'All verified TEXT assets in {len(cfg["asset_queues"])} declared queue snapshots. Page inclusions are diagnostic; they do not prove complete derivative or rendered/table fidelity. Duplicate formats are not independent knowledge records.')
        atomic_json(ROOT/'data/manifests'/run_id/'consumption.json',result);return result


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--config',required=True,type=Path);ap.add_argument('--run-id',required=True);a=ap.parse_args();print(json.dumps(run(a.config.resolve(),a.run_id),indent=2))
