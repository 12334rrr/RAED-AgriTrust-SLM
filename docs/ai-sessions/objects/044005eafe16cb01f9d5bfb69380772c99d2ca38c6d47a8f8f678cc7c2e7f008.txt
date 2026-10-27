"""Consume frozen agricultural archive version/series partitions as statistics.

Rows, nulls, aggregates, archived sources and consultation knowledge have
separate identities/counts. Failed/partial series never count as completed.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import time
import urllib.parse

from .acquisition import SCHEMA,lease
from .data_pipeline.contract import digest,file_hash
from .data_pipeline.inventory import atomic_json,now
from .worldbank import WorldBankCurlQueue,parse_page as basic_page,NumberLexeme
from .worldbank_series import frozen_catalog

VERSION='worldbank-agriculture-versioned-statistics-v1'
RIGHTS={p:('yes'if p=='download'else'unknown')for p in ('download','index','train','distill','redistribute','external_teacher')}


def archive_jobs(root,cfg):
    rows=frozen_catalog(root,cfg['catalogue'],cfg['topic_id'])
    selected=[dict(row,catalogue_ordinal=i) for i,row in enumerate(rows) if row['source']['id']=='57']
    if len(selected)!=cfg['expected_archive_series']:raise ValueError('archive series scope changed')
    path=root/cfg['versions']['path']
    if not path.resolve().is_relative_to(root)or file_hash(path)!=cfg['versions']['sha256']:raise ValueError('version inventory changed')
    d=json.loads(path.read_text());sources=d.get('source',[])
    if (int(d['pages'])!=1 or len(sources)!=1 or sources[0]['id']!='57'):raise ValueError('incomplete/wrong-source version inventory')
    concepts=sources[0]['concept']
    if len(concepts)!=1 or concepts[0]['id']!='Version':raise ValueError('unexpected version concept')
    versions=concepts[0]['variable'];ids=[r['id']for r in versions]
    if len(ids)!=int(d['total'])or len(set(ids))!=len(ids)or not all(re.fullmatch(r'\d{6}',v)for v in ids):raise ValueError('version IDs are incomplete or ambiguous')
    return [dict(row,version_id=v['id'],version_label=v['value'],version_ordinal=ids.index(v['id']))
            for v in sorted(versions,key=lambda v:v['id'],reverse=True) for row in selected]


def parse_page(body,expected_page):
    data=json.loads(body,parse_int=NumberLexeme,parse_float=NumberLexeme)
    if not isinstance(data,dict)or not isinstance(data.get('source'),dict):raise ValueError('archive response lacks a source/data object')
    meta={k:data[k]for k in ('page','pages','per_page','total','lastupdated')}
    page,pages,total,per_page=(int(meta[k]) for k in ('page','pages','total','per_page'))
    rows=data['source'].get('data')
    if (not isinstance(rows,list)or str(data['source'].get('id'))!='57' or page!=expected_page
            or not 1<=page<=pages or not 1<=per_page<=10000 or total<0
            or len(rows)!=min(per_page,max(0,total-(page-1)*per_page))):raise ValueError('archive pagination/source/rows inconsistent')
    meta['sourceid']='57'
    return meta,rows


def observation(row,*,indicator_id,source_id,version_id,geo_metadata,raw_path,raw_sha256,ordinal):
    variables=row.get('variable')
    if not isinstance(variables,list):raise ValueError('archive variables missing')
    concepts={v['concept']:v for v in variables}
    if len(concepts)!=len(variables)or set(concepts)!={'Country','Series','Time','Version'}:raise ValueError('archive dimensions missing/duplicated/unknown')
    if source_id!='57'or concepts['Series']['id']!=indicator_id or concepts['Version']['id']!=version_id:raise ValueError('archive observation outside frozen series/version')
    geo=concepts['Country']['id'];period=concepts['Time']['id']
    if not isinstance(geo,str)or not geo or not isinstance(period,str)or not period:raise ValueError('archive geography/period identity missing')
    value=row.get('value')
    if value is None and 'value'in row:typed=dict(type='null',lexeme=None)
    elif isinstance(value,NumberLexeme):typed=dict(type='json_number',lexeme=str(value))
    else:raise ValueError('archive value is neither original JSON number nor null')
    entity=geo_metadata.get(geo)
    kind=('aggregate'if entity.get('region',{}).get('value')=='Aggregates'else'country_or_economy')if entity else'unclassified'
    return dict(schema_version=VERSION,source_id=source_id,indicator_id=indicator_id,version_id=version_id,
                version_label_original=concepts['Version'].get('value'),geo_entity_id='wb-archive-country:'+geo,
                country_id_original=geo,geo_entity_name=concepts['Country'].get('value'),geo_entity_type=kind,
                period=period,time_label_original=concepts['Time'].get('value'),value=typed,unit_original=None,
                variables_original=variables,source_path=raw_path,source_sha256=raw_sha256,
                source_json_pointer=f'/source/data/{ordinal}',role='versioned_statistical_observation_quarantined_not_knowledge',formal_R1=0,
                scope='Provider Country IDs and Time IDs preserved without ISO/unit inference. Version snapshots may repeat values; not independent knowledge or downstream permission.')


def harvest(root,config_path,run_id):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not config_path.is_relative_to(root)or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,70}',run_id):raise ValueError('unsafe World Bank run/config')
    cfg=json.loads(config_path.read_text());config_sha=file_hash(config_path);module_sha=file_hash(Path(__file__))
    transport_sha=file_hash(Path(__file__).with_name('worldbank.py'))
    if transport_sha!=cfg['transport']['module_sha256']:raise ValueError('frozen transport implementation changed')
    if not 1<=cfg['max_pages_total']<=5000 or not 0<cfg['max_hours']<=24:raise ValueError('invalid work budget')
    jobs=archive_jobs(root,cfg);geo_path=root/cfg['geography']['path']
    if not geo_path.resolve().is_relative_to(root)or file_hash(geo_path)!=cfg['geography']['sha256']:raise ValueError('geography input changed')
    gm,geos=basic_page(geo_path.read_bytes(),1)
    if int(gm['pages'])!=1:raise ValueError('incomplete geography metadata')
    geo={row['id']:row for row in geos}
    if len(geo)!=len(geos):raise ValueError('ambiguous geography identity')
    cached={};cache_bindings=[]
    for ref in cfg.get('cached_queues',[]):
        pp=root/ref['plan'];sp=root/ref['status']
        if (not pp.resolve().is_relative_to(root)or not sp.resolve().is_relative_to(root)
                or file_hash(pp)!=ref['plan_sha256']or file_hash(sp)!=ref['status_sha256']):
            raise ValueError('cached queue snapshot changed')
        plan=json.loads(pp.read_text());state=json.loads(sp.read_text())
        if state['plan_sha256']!=digest(plan):raise ValueError('cached queue plan binding mismatch')
        for item in state['objects']:
            if item['state']=='blocked_access':raise ValueError('previous host denial cannot be bypassed by cache recovery')
            if item['state']!='downloaded_verified':continue
            spec=next(o for o in plan['objects']if o['object_id']==item['id'])
            if (item['spec']!=spec or spec.get('rights',{}).get('download')!='yes'
                    or file_hash(root/spec['path'])!=item['sha256']
                    or (root/spec['path']).stat().st_size!=item['bytes']):
                raise ValueError('cached verified source changed')
            if spec['url']in cached:raise ValueError('ambiguous cached API response')
            cached[spec['url']]=(spec,item,pp)
        cache_bindings.extend([(pp,ref['plan_sha256']),(sp,ref['status_sha256'])])
    work=root/'data/interim'/run_id;dest=root/'data/quarantine/worldbank'/run_id
    manifest=root/'data/manifests'/run_id/'consumption.json';deadline=time.monotonic()+cfg['max_hours']*3600
    states=[];pages=[];host_stop=False

    def report(status,**extra):
        atomic_json(work/'_status.json',dict(at=now(),run_id=run_id,pid=os.getpid(),status=status,
                    expected_partitions=len(jobs),completed_partitions=sum(s['status']=='complete'for s in states),
                    pages_completed=len(pages),config_sha256=config_sha,module_sha256=module_sha,
                    cost=0,teacher_calls=0,formal_R1=0,formal_R3=0,formal_R4=0,**extra))

    with lease(work/'_worker.lock'):
        if dest.exists()or manifest.exists()or(work/'_observations.sqlite').exists():raise FileExistsError('immutable/partial statistical run already exists')
        db=sqlite3.connect(work/'_observations.sqlite');db.executescript('CREATE TABLE observations(series TEXT,geo TEXT,period TEXT,signature TEXT,payload TEXT,PRIMARY KEY(series,geo,period));CREATE TABLE completed(series TEXT PRIMARY KEY);')
        try:
            for ordinal,job in enumerate(jobs):
                sid=job['source']['id'];code=job['id'];series=sid+':'+code+':'+job['version_id'];advertised=None;page=1;row_count=0
                if host_stop or len(pages)>=cfg['max_pages_total']or time.monotonic()>=deadline:
                    states.append(dict(series=series,status='deferred_access_or_resource_budget'));continue
                try:
                    while True:
                        if (len(pages)>=cfg['max_pages_total']or time.monotonic()>=deadline
                                or shutil.disk_usage(root).free<cfg['reserve_bytes']+64*2**20):
                            host_stop=True;raise ValueError('series_partial_resource_budget')
                        subrun=f'{run_id}-s{ordinal:03d}-p{page:03d}'
                        url='https://api.worldbank.org/v2/sources/57/Country/all/Series/'+urllib.parse.quote(code,safe='')+'/Time/all/Version/'+job['version_id']+'/data?'+urllib.parse.urlencode(dict(format='json',per_page=10000,page=page))
                        spec=dict(object_id='observations',source_id='worldbank-public-indicators-api',url=url,
                                  path=f'data/raw/external/worldbank/{run_id}/s{ordinal:03d}-p{page:03d}.json',format='json',
                                  max_bytes=16*2**20,expected_bytes=None,expected_sha256=None,
                                  dataset=f'世界银行历史农业统计 {series}[版本观测隔离:非独立知识/用途未审]',rights=RIGHTS)
                        plan=dict(schema_version=SCHEMA,run_id=subrun,spend_cap=0,
                            sources=[dict(source_id=spec['source_id'],official_entry_url='https://data.worldbank.org/summary-terms-of-use',
                                status='eligible_for_download',review_method='official_public_API_checked',human_review_performed=False)],
                            objects=[spec],allowed_hosts=['api.worldbank.org'],transport=cfg['transport'],max_requests=2,max_attempts=2,
                            max_transfer_bytes=16*2**20,expanded_max_bytes=16*2**20,reserve_bytes=cfg['reserve_bytes'],
                            timeout_seconds=35,min_interval_seconds=1.1)
                        plan_path=work/f'_s{ordinal:03d}-p{page:03d}.json'
                        held=cached.get(url)
                        if held:
                            spec,verified,plan_path=held
                            outcome={'status':'snapshot_complete','objects':[verified]}
                            report('consuming_verified_held_response',series=series,page=page)
                        else:atomic_json(plan_path,plan)
                        report('acquiring_statistical_series',active_queue=subrun,series=series,page=page)
                        queue=None if held else WorldBankCurlQueue(root,plan)
                        while not held:
                            outcome=queue.run()
                            if outcome['status']=='snapshot_complete':break
                            if any(o['state']=='blocked_access'for o in outcome['objects']):
                                host_stop=True;raise ValueError('public_API_host_access_denied_remaining_series_stopped')
                            qp=root/'data/interim'/subrun/'_queue.sqlite'
                            with sqlite3.connect(qp.resolve().as_uri()+'?mode=ro',uri=True)as qdb:
                                next_retry=qdb.execute("SELECT MIN(MAX(o.next_retry,s.next_retry)) FROM object o JOIN source s ON o.source_id=s.id WHERE o.state IN ('queued','retry_wait') AND o.attempts<2 AND s.blocked=0").fetchone()[0]
                                source_cooldown=qdb.execute('SELECT MAX(next_retry) FROM source').fetchone()[0]or 0
                            if next_retry is None:
                                if source_cooldown>time.time():
                                    host_stop=True;raise ValueError('host_cooldown_outlasts_retry_budget_remaining_series_deferred')
                                raise ValueError('page_failed_or_resource_blocked')
                            if time.monotonic()+max(0,next_retry-time.time())>=deadline:raise ValueError('series_partial_retry_deadline')
                            while time.time()<next_retry:
                                report('retry_cooldown_same_page',active_queue=subrun,series=series,next_retry_at=next_retry)
                                time.sleep(min(30,max(.1,next_retry-time.time())))
                        raw=root/spec['path'];sha=file_hash(raw);verified=outcome['objects'][0]
                        if verified['state']!='downloaded_verified'or sha!=verified['sha256']:raise ValueError('observation response is not verified')
                        meta,rows=parse_page(raw.read_bytes(),page);current=(int(meta['total']),int(meta['pages']))
                        if str(meta.get('sourceid'))!=sid:raise ValueError('API returned a different data source')
                        if advertised is None:advertised=current
                        elif advertised!=current:raise ValueError('series page totals changed during acquisition')
                        for index,row in enumerate(rows):
                            value=observation(row,indicator_id=code,source_id=sid,version_id=job['version_id'],geo_metadata=geo,raw_path=spec['path'],raw_sha256=sha,ordinal=index)
                            value.update(indicator_metadata_source=cfg['catalogue']['path'],indicator_metadata_sha256=cfg['catalogue']['sha256'],
                                         indicator_metadata_json_pointer=f"/1/{job['catalogue_ordinal']}",unit_metadata_original=job.get('unit'),
                                         version_metadata_source=cfg['versions']['path'],version_metadata_sha256=cfg['versions']['sha256'],
                                         version_metadata_json_pointer=f"/source/0/concept/0/variable/{job['version_ordinal']}")
                            signature=digest({k:v for k,v in value.items()if k not in ('source_path','source_sha256','source_json_pointer')})
                            prior=db.execute('SELECT signature FROM observations WHERE series=? AND geo=? AND period=?',(series,value['geo_entity_id'],value['period'])).fetchone()
                            if prior and prior[0]!=signature:raise ValueError('statistical key changed during frozen series')
                            db.execute('INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?)',(series,value['geo_entity_id'],value['period'],signature,json.dumps(value,ensure_ascii=False)))
                            row_count+=1
                        db.commit();pages.append(dict(series=series,page=page,path=spec['path'],sha256=sha,rows=len(rows),plan_path=str(plan_path.relative_to(root)),plan_sha256=file_hash(plan_path)))
                        if page==advertised[1]:break
                        page+=1
                    distinct=db.execute('SELECT COUNT(*) FROM observations WHERE series=?',(series,)).fetchone()[0]
                    if row_count!=advertised[0]or distinct!=advertised[0]:raise ValueError('series unique observations differ from advertised total')
                    db.execute('INSERT INTO completed VALUES(?)',(series,));db.commit()
                    states.append(dict(series=series,status='complete',rows=distinct,pages=advertised[1],source_name=job['source']['value']))
                except (ValueError,OSError,KeyError)as exc:
                    states.append(dict(series=series,status='partial_or_failed',reason=type(exc).__name__+': '+str(exc)))
                    # Source-specific API/schema errors are isolated; access denial stops this host.
                    # A shared 429 cooldown is consumed on the same queue before any other page.
            for path,sha in [(config_path,config_sha),(Path(__file__),module_sha),(Path(__file__).with_name('worldbank.py'),transport_sha),
                             (root/cfg['catalogue']['path'],cfg['catalogue']['sha256']),(geo_path,cfg['geography']['sha256']),(root/cfg['versions']['path'],cfg['versions']['sha256'])]+cache_bindings+[(root/p['path'],p['sha256'])for p in pages]:
                if file_hash(path)!=sha:raise ValueError('frozen statistical input/implementation changed')
            dest.mkdir(parents=True);output=dest/'observations.jsonl';n=nonnull=nulls=aggregates=0
            with output.open('x')as writer:
                for payload, in db.execute('SELECT payload FROM observations JOIN completed USING(series) ORDER BY series,geo,period'):
                    row=json.loads(payload);writer.write(payload+'\n');n+=1
                    nulls+=row['value']['type']=='null';nonnull+=row['value']['type']!='null';aggregates+=row['geo_entity_type']=='aggregate'
            result=dict(schema_version=VERSION,at=now(),run_id=run_id,status='declared_series_complete'if all(s['status']=='complete'for s in states)else'partial_statistical_partition',
                        expected_partitions=len(jobs),completed_partitions=sum(s['status']=='complete'for s in states),series=states,pages=pages,
                        observation_rows=n,nonnull_observation_rows=nonnull,null_observation_rows=nulls,aggregate_observation_rows=aggregates,
                        staged_partial_rows=db.execute('SELECT COUNT(*) FROM observations WHERE series NOT IN (SELECT series FROM completed)').fetchone()[0],
                        observations_path=str(output.relative_to(root)),observations_sha256=file_hash(output),config_sha256=config_sha,module_sha256=module_sha,
                        cached_queue_count=len(cfg.get('cached_queues',[])),
                        formal_R1=0,formal_R3=0,formal_R4=0,teacher_calls=0,cost=0,
                        scope='All frozen version IDs crossed with source57 agriculture series are declared; only completed version+series partitions exported. '
                              'Version snapshots, current source observations, nulls and aggregate geography remain separate. Incomplete series retained outside the completed export. '
                              'Statistics are typed observations, not knowledge fragments or downstream permission/consultation acceptance.')
            atomic_json(manifest,result);report(result['status'],observation_rows=n);return result
        finally:db.close()
