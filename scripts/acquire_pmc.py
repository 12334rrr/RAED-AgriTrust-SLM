"""PMC eSearch -> official S3 metadata -> article-level CC BY/CC0 JATS.

Frozen search input remains partial until every year/page is enumerated. No
legacy FTP, scraped PMC article pages, media, accounts or paid calls are used.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse
import sqlite3
import time
from copy import deepcopy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import Queue,SCHEMA
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.pmc_preflight import partition


def base_plan(run_id,source_id,objects):
    return dict(schema_version=SCHEMA,run_id=run_id,spend_cap=0,
        sources=[dict(source_id=source_id,official_entry_url='https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/',
            status='eligible_for_download',review_method='official_source_checked',human_review_performed=False,
            expected_objects=len(objects),license_scope='per-article metadata license; media and third-party exceptions separate')],
        objects=objects,allowed_hosts=['pmc-oa-opendata.s3.amazonaws.com'],max_requests=max(10,len(objects)*3),
        max_attempts=3,max_transfer_bytes=8*2**30,expanded_max_bytes=32*2**20,reserve_bytes=80*2**30,
        timeout_seconds=45,min_interval_seconds=1)


def frozen(path,payload):
    if path.exists():
        old=json.loads(path.read_text())
        if old!=payload:
            raise ValueError('Frozen plan differs; use a fresh wave ID')
    else:
        atomic_json(path,payload)


def run(root,search_path,prefix,directory,versions_path=None):
    data=json.loads(search_path.read_text())['esearchresult']
    ids=data['idlist']
    if len(ids)!=len(set(ids)) or not all(re.fullmatch(r'\d+',s) for s in ids):
        raise ValueError('unexpected eSearch ID schema')
    directory.mkdir(parents=True,exist_ok=True)
    rights={k:('yes' if k=='download' else 'unknown') for k in ['download','index','train','distill','redistribute','external_teacher']}
    sid='pmc-oa-s3-metadata'
    objects=[dict(object_id='PMC'+pid+'.1.metadata',source_id=sid,
        url=f'https://pmc-oa-opendata.s3.amazonaws.com/metadata/PMC{pid}.1.json',
        path=f'data/raw/external/pmc/{prefix}/metadata/PMC{pid}.1.json',expected_bytes=None,
        expected_sha256=None,max_bytes=2**20,format='json',dataset='PMC元数据[非知识正文]',rights=rights,
        version_selection='version 1 probed; missing versions require S3 prefix enumeration, not assumed absent article') for pid in ids]
    if versions_path:
        versions=json.loads(versions_path.read_text())['selected_versions']
        version_sha256=file_hash(versions_path)
        for pid,obj in zip(ids,objects):
            selected=versions.get(pid)
            if selected:
                key=selected['metadata_key'];name=Path(key).name
                if not re.fullmatch(r'PMC'+re.escape(pid)+r'\.\d+\.json',name):raise ValueError('version selection ID mismatch')
                obj.update(object_id=name[:-5]+'.metadata',url='https://pmc-oa-opendata.s3.amazonaws.com/'+key,
                           path=f'data/raw/external/pmc/{prefix}/metadata/{name}',expected_md5=selected['metadata_md5'],
                           version_selection='highest version in frozen daily inventory',version_inventory_sha256=version_sha256)
    def execute(plan):
        result=Queue(root,plan).run()
        # New inventory-selected waves finish their retryable queue before
        # freezing normalization inputs. Legacy completed plans stay unchanged.
        if not versions_path:return result
        deadline=time.time()+24*3600
        while result['status']!='snapshot_complete' and time.time()<deadline:
            queue_path=root/'data/interim'/plan['run_id']/'_queue.sqlite'
            with sqlite3.connect(queue_path) as db:
                row=db.execute("SELECT MIN(MAX(o.next_retry,s.next_retry)) FROM object o JOIN source s ON o.source_id=s.id WHERE o.state IN ('queued','retry_wait') AND o.attempts<? AND s.blocked=0",(plan['max_attempts'],)).fetchone()
            if (row[0] is None or result['requests']>=plan['max_requests']
                    or result['transferred_bytes']>=plan['max_transfer_bytes']):return result
            print(json.dumps(dict(phase='source_cooldown_or_retry',run_id=plan['run_id'],next_retry_at=row[0],at=now())),flush=True)
            time.sleep(min(30,max(1,row[0]-time.time())))
            result=Queue(root,plan).run()
        return result
    plan=base_plan(prefix+'-metadata',sid,objects)
    frozen(directory/'pmc-metadata.json',plan)
    result=execute(plan)
    metadata_result=result
    metadata_verified={o['id']:o for o in result['objects'] if o['state']=='downloaded_verified'}
    xml_objects=[];exclusions=[]
    for obj in objects:
        path=root/obj['path']
        if obj['object_id'] not in metadata_verified or not path.exists():
            exclusions.append({'pmcid':obj['object_id'],'reason':'metadata_unavailable_or_version_unresolved'})
            continue
        if file_hash(path)!=metadata_verified[obj['object_id']]['sha256']:
            exclusions.append({'pmcid':obj['object_id'],'reason':'verified_metadata_hash_changed'})
            continue
        meta=json.loads(path.read_text())
        license_code=meta.get('license_code')
        if not meta.get('is_pmc_openaccess') or meta.get('is_retracted') or license_code not in ('CC BY','CC0'):
            exclusions.append({'pmcid':meta.get('pmcid'),'reason':'article_license_or_retraction_not_in_selected_partition','license':license_code})
            continue
        medical_pattern=(r'\b(?:dental|dentistry|endodontics?|orthodontics?)\b|root canal' if versions_path else r'dent|apical|endodont|root canal|sourdough')
        if re.search(medical_pattern,meta.get('title',''),re.I):
            exclusions.append({'pmcid':meta['pmcid'],'reason':'selected_consultation_scope_excluded'})
            continue
        s3=urllib.parse.urlsplit(meta.get('xml_url',''))
        md5=dict(urllib.parse.parse_qsl(s3.query)).get('md5')
        if s3.scheme!='s3' or s3.netloc!='pmc-oa-opendata' or not re.fullmatch('[a-f0-9]{32}',md5 or '') or '..' in Path(s3.path).parts:
            exclusions.append({'pmcid':meta['pmcid'],'reason':'unknown_S3_or_checksum_schema'})
            continue
        filename=Path(s3.path).name
        if not re.fullmatch(r'PMC\d+\.\d+\.xml',filename):
            raise ValueError('unknown article XML key')
        xml_objects.append(dict(object_id=filename,source_id='pmc-oa-s3-fulltext',
            url='https://pmc-oa-opendata.s3.amazonaws.com'+s3.path,
            path=f'data/raw/external/pmc/{prefix}/xml/{filename}',format='jats',max_bytes=32*2**20,
            expected_bytes=None,expected_sha256=None,expected_md5=md5,
            dataset='PMC研究全文[逐篇许可:下游待审]',rights=rights,license_name=license_code,
            rights_evidence_refs=[obj['path']],metadata_sha256=file_hash(path),upstream_release=str(meta.get('version'))))
    atomic_json(root/'data/interim'/prefix/'_article-selection.json',dict(
        search_total=int(data['count']),selected_search_ids=len(ids),search_snapshot_sha256=file_hash(search_path),
        scope_status='partial_search_not_exhaustive',fulltext_objects=len(xml_objects),excluded=exclusions,at=now()))
    if not xml_objects:
        return {'status':'no_usable_data','metadata':result['verified_objects']}
    plan=base_plan(prefix+'-fulltext','pmc-oa-s3-fulltext',xml_objects)
    frozen(directory/'pmc-fulltext.json',plan)
    result=execute(plan)
    available,body_exclusions=partition(root,xml_objects,result)
    atomic_json(root/'data/manifests'/prefix/'normalization-preflight.json',dict(
        schema_version='pmc-normalization-preflight-v1',at=now(),run_id=prefix,
        verified_original_assets=result['verified_objects'],normalizable_fulltext_assets=len(available),
        exclusions=body_exclusions,formal_R1=0,scope='Per-asset verified SHA/body projection; no downstream permission or factual approval. All originals retained.'))
    # Freeze a concrete selected-input config; no fabricated roles or acceptance.
    cfg=json.loads((root/'configs/acquisition/20261024/full-article.json').read_text())
    cfg['inputs']['selected_paths']=[o['path'] for o in available]
    cfg['inputs']['typed_inputs']=[dict(path=o['path'],adapter='jats_xml',dataset='PMC-OA-JATS',
        source_url='https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/',revision=prefix,original_split='unassigned') for o in available]
    source_rows=[]
    for obj in available:
        sid='pmc-'+obj['object_id'].split('.')[0].lower()
        url='https://pmc.ncbi.nlm.nih.gov/articles/'+obj['object_id'].split('.')[0]+'/'
        source_rows.append(dict(source_id=sid,status='rights_review',rights=rights,
            publisher='PMC article authors',title=obj['object_id'],canonical_url=url,retrieved_at='2026-10-24',
            document_type='other',authority_level='other',contains_personal_data=False,
            permission_evidence_ref=obj['rights_evidence_refs'][0],reviewer=None,reviewed_at=None,
            review_due_at=None,retention_rule=None))
        next(t for t in cfg['inputs']['typed_inputs'] if t['path']==obj['path'])['source_url']=url
    ledger=root/'data/manifests'/prefix/'sources.normalization.json'
    atomic_json(ledger,{'schema_version':'1.0','records':source_rows})
    cfg['inputs']['source_ledgers']=[ledger.relative_to(root).as_posix()]
    cfg['inputs']['provenance_logs']=[];cfg['inputs']['html_profiles']={}
    baseline_refs=[]
    for marker in sorted((root/'data/processed/full-unification').glob('*/COMPLETED')):
        run=marker.parent.name
        if run=='rebuild-20261020-01-full' or run.startswith('global-wave') or run.startswith('global-pmc-'):
            path=root/'data/quarantine/full-unification'/run/'state.sqlite'
            baseline_refs.append(dict(path=path.relative_to(root).as_posix(),sha256=file_hash(path)))
    cfg['inputs']['baseline_snapshots']=baseline_refs
    atomic_json(directory/'pmc-unification.json',cfg)
    if available:
        command=[sys.executable,'-u','-m','raed_agritrust.cli','data-unify','--root',str(root),
                 '--config',str(directory/'pmc-unification.json'),'--run-id',prefix+'-normalized']
        import os
        environment={**os.environ,'PYTHONPATH':str(root/'src')}
        subprocess.run(command,cwd=root,env=environment,check=True)
        subprocess.run([sys.executable,str(root/'scripts/release_acquisition_wave.py'),
            '--base-run',prefix+'-normalized','--plan',str(directory/'pmc-fulltext.json'),
            '--output-id',prefix+'-index','--source-ledger',ledger.relative_to(root).as_posix()],cwd=root,env=environment,check=True)
    return {'status':('snapshot_complete' if result['status']=='snapshot_complete' and metadata_result['status']=='snapshot_complete' else 'partial_ready'),
            'metadata_status':metadata_result['status'],'metadata_verified':metadata_result['verified_objects'],
            'metadata_selected':len(ids),'fulltext_verified':len(available),
            'unification_config':str(directory/'pmc-unification.json')}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=ROOT)
    ap.add_argument('--search',type=Path,required=True)
    ap.add_argument('--run-id',default='global-pmc-20261024-01')
    ap.add_argument('--config-dir',type=Path,required=True)
    ap.add_argument('--versions',type=Path,help='Frozen daily-inventory version selection; leaves legacy plans unchanged')
    args=ap.parse_args()
    exit_code=1
    try:
        result=run(args.root,args.search,args.run_id,args.config_dir,args.versions)
        print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
        exit_code=0
    finally:
        atomic_json(args.root/'data/interim'/args.run_id/'_exit.json',{'exit_code':exit_code,'at':now()})

if __name__=='__main__':
    main()
