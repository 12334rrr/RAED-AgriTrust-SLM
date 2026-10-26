"""Acquire whole declared CGSpace CC BY 4.0 item window and original/TEXT files.

The repository-supplied TEXT derivative is retained alongside the original PDF;
it is not assumed layout faithful, complete or consultation-index qualified.
"""
import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import Queue,lease
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now

RIGHTS={k:('yes' if k=='download' else 'unknown') for k in ('download','index','train','distill','redistribute','external_teacher')}


def object_spec(key,url,path,format='json',**extra):
    if urlsplit(url).hostname!='cgspace.cgiar.org':raise ValueError('off-repository attachment')
    return dict(object_id=key,source_id='cgspace-ccby4-window',url=url,path=path,format=format,
                expected_bytes=None,expected_sha256=None,max_bytes=64*2**20 if format=='pdf' else 8*2**20,
                dataset='CGSpace逐项许可全文[CC BY 4.0:下游待审]',rights=RIGHTS,**extra)


def run(args):
    directory=ROOT/'data/interim'/args.run_id
    configs=directory/'_configs';base='data/raw/external/cgspace/'+args.run_id+'/'
    def phase(name,objects):
        plan=dict(schema_version='public-acquisition-queue-v1',run_id=args.run_id+'-'+name,spend_cap=0,
                  sources=[dict(source_id='cgspace-ccby4-window',official_entry_url='https://cgspace.cgiar.org/server/api',
                                review_method='official_source_checked',human_review_performed=False,
                                scope='CC-BY-4.0 item metadata selection; per-file exceptions unresolved',rights=RIGHTS)],
                  objects=objects,allowed_hosts=['cgspace.cgiar.org'],max_requests=max(10,3*len(objects)),max_attempts=3,
                  max_transfer_bytes=4*2**30,expanded_max_bytes=64*2**20,reserve_bytes=100*2**30,
                  timeout_seconds=60,min_interval_seconds=2)
        path=configs/(name+'.json')
        if path.exists() and json.loads(path.read_text())!=plan:raise ValueError('frozen phase changed; use new run ID')
        if not path.exists():atomic_json(path,plan)
        result=Queue(ROOT,plan).run()
        atomic_json(directory/'_status.json',dict(status=result['status'],phase=name,at=now(),verified_objects=result['verified_objects'],expected_objects=len(objects)))
        return result
    def pending(result):
        with sqlite3.connect(ROOT/'data/interim'/result['run_id']/'_queue.sqlite') as db:
            if db.execute('SELECT COUNT(*) FROM source WHERE blocked=1').fetchone()[0]:
                raise ValueError('CGSpace host access denied; stop this window without requesting other phases')
        return any(o['state'] in ('queued','retry_wait','downloading') and o['attempts']<3 for o in result['objects'])
    payload=json.loads(args.search.read_text())
    hits=payload['_embedded']['searchResult']['_embedded']['objects']
    selected=[]
    for hit in hits:
        item=hit['_embedded']['indexableObject'];licenses=[x['value'] for x in item['metadata'].get('dcterms.license',[])]
        if licenses==['CC-BY-4.0'] and re.fullmatch(r'[0-9a-f-]{36}',item['uuid']):selected.append(item)
    items=[object_spec(i['uuid'],i['_links']['self']['href'],base+'items/'+i['uuid']+'.json') for i in selected]
    result=phase('items',items)
    if pending(result):return False
    selected=[json.loads((ROOT/o['path']).read_text()) for o in items if (ROOT/o['path']).exists()]
    selected=[i for i in selected if [v['value'] for v in i['metadata'].get('dcterms.license',[])]==['CC-BY-4.0']]
    bundles=[object_spec(i['uuid'],i['_links']['bundles']['href']+'?size=100',base+'bundles/'+i['uuid']+'.json') for i in selected]
    if pending(phase('bundles',bundles)):return False
    streams=[];bundle_items={};exclusions=[]
    for spec in bundles:
        if not (ROOT/spec['path']).exists():continue
        data=json.loads((ROOT/spec['path']).read_text())
        if data['page']['totalPages']>1:
            exclusions.append(dict(item=spec['object_id'],reason='bundle_pagination_requires_partition'));continue
        for b in data.get('_embedded',{}).get('bundles',[]):
            if b['name'] not in ('ORIGINAL','TEXT'):continue
            key=b['uuid'];bundle_items[key]=(spec['object_id'],b['name'])
            streams.append(object_spec(key,b['_links']['bitstreams']['href']+'?size=100',base+'bitstreams/'+key+'.json'))
    if pending(phase('bitstreams',streams)):return False
    assets=[]
    for spec in streams:
        if not (ROOT/spec['path']).exists():continue
        data=json.loads((ROOT/spec['path']).read_text());item,bundle=bundle_items[spec['object_id']]
        if data['page']['totalPages']>1:
            exclusions.append(dict(item=item,reason='bitstream_pagination_requires_partition'));continue
        for b in data.get('_embedded',{}).get('bitstreams',[]):
            kind='pdf' if bundle=='ORIGINAL' and b['name'].lower().endswith('.pdf') else 'utf8-text' if bundle=='TEXT' and b['name'].lower().endswith('.txt') else None
            checksum=b.get('checkSum',{})
            if not kind or checksum.get('checkSumAlgorithm')!='MD5' or not re.fullmatch('[a-f0-9]{32}',checksum.get('value','')):
                exclusions.append(dict(item=item,bitstream=b['uuid'],reason='format_or_checksum_not_in_declared_partition'));continue
            obj=object_spec(b['uuid'],b['_links']['content']['href'],base+'assets/'+b['uuid']+('.pdf' if kind=='pdf' else '.txt'),format=kind,
                            expected_md5=checksum['value'],item_uuid=item,bundle=bundle,original_filename=b['name'],
                            rights_evidence_refs=[base+'items/'+item+'.json',spec['path']])
            obj['expected_bytes']=int(b['sizeBytes']);assets.append(obj)
    result=phase('assets',assets)
    if pending(result):return False
    # This typed fulltext view is quarantined; it does not enter v1 document contracts.
    output=ROOT/'data/quarantine/cgspace'/args.run_id/'fulltext.jsonl';output.parent.mkdir(parents=True,exist_ok=True)
    item_map={i['uuid']:i for i in selected};bodies=0;characters=0
    with output.open('w',encoding='utf-8') as f:
        for obj in assets:
            if obj['format']!='utf8-text' or not (ROOT/obj['path']).exists():continue
            text=(ROOT/obj['path']).read_text(encoding='utf-8-sig');item=item_map[obj['item_uuid']]
            pdfs=[dict(path=a['path'],sha256=file_hash(ROOT/a['path'])) for a in assets if a['item_uuid']==item['uuid'] and a['format']=='pdf' and (ROOT/a['path']).exists()]
            record=dict(item_uuid=item['uuid'],title=item['name'],metadata=item['metadata'],text=text,
                        text_path=obj['path'],text_sha256=file_hash(ROOT/obj['path']),original_pdfs=pdfs,
                        source_url='https://cgspace.cgiar.org/handle/'+item['handle'],rights=RIGHTS,
                        role='repository_fulltext_derivative_unverified_layout',formal_R1=0)
            f.write(json.dumps(record,ensure_ascii=False)+'\n');bodies+=1;characters+=len(text)
    atomic_json(ROOT/'data/manifests'/args.run_id/'consumption.json',dict(schema_version='cgspace-fulltext-consumption-v1',
        status='partial_normalized_quarantined',at=now(),run_id=args.run_id,selected_items=len(selected),
        expected_assets=len(assets),verified_assets=result['verified_objects'],fulltext_records=bodies,characters=characters,
        acquisition_failures=[dict(id=o['id'],state=o['state'],error=o['error'],attempts=o['attempts']) for o in result['objects'] if o['state']!='downloaded_verified'],
        fulltext_path=str(output.relative_to(ROOT)),fulltext_sha256=file_hash(output),formal_R1=0,formal_R3=0,formal_R4=0,
        exclusions=exclusions,search_snapshot_sha256=file_hash(args.search),scope='Declared input page only; PDF/TEXT alignment, third-party exceptions and global dedup not yet measured'))
    return True


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--search',required=True,type=Path);ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=24)
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24]')
    with lease(ROOT/'data/interim'/args.run_id/'_controller.lock'):
        if (ROOT/'data/manifests'/args.run_id/'consumption.json').exists():
            print('Completed declared window is frozen; use a fresh run ID for changed scope or renewed retries.')
            raise SystemExit(0)
        deadline=time.time()+args.max_hours*3600
        completed=False
        while time.time()<deadline:
            if run(args):completed=True;break
            time.sleep(30)
        if not completed:
            atomic_json(ROOT/'data/interim'/args.run_id/'_status.json',dict(status='time_cap_checkpoint',at=now()))
            raise SystemExit(2)
