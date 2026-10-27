"""Freeze all pages of a declared public World Bank document discovery query.

Catalogue identities/links are quarantined; no body licence or R1 inference.
"""
import json,os,re,sqlite3,time,urllib.parse
from pathlib import Path
from .acquisition import lease
from .dashboard.acquisition import live_lease
from .data_pipeline.inventory import atomic_json,now
from .data_pipeline.contract import digest,file_hash
from .worldbank_documents import WorldBankDocumentsCurlQueue

VERSION='worldbank-public-document-catalogue-v2'


def parse_page(body,offset,rows):
    d=json.loads(body)
    if not isinstance(d,dict)or not isinstance(d.get('documents'),dict):raise ValueError('document API error or missing document object')
    if type(d.get('total')) is not int or d['total']<0 or d.get('os')!=offset or d.get('rows')!=rows:raise ValueError('document pagination changed')
    records=[]
    for key,value in d['documents'].items():
        if key=='facets':continue
        if not re.fullmatch(r'D\d+',key)or not isinstance(value,dict)or value.get('id')!=key[1:]:raise ValueError('ambiguous document identity')
        records.append((key,value))
    if len(records)!=min(rows,max(0,d['total']-offset)):raise ValueError('document count differs from advertised page')
    return d['total'],records


def harvest(root,config_path,run):
    root=Path(root).resolve();config_path=Path(config_path).resolve()
    if not config_path.is_relative_to(root)or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,70}',run):raise ValueError('invalid catalogue run/config')
    cfg=json.loads(config_path.read_text());configsha=file_hash(config_path);modulesha=file_hash(Path(__file__));transport=Path(__file__).with_name('worldbank_documents.py')
    if file_hash(transport)!=cfg['transport_sha256']:raise ValueError('document transport changed')
    if not 1<=cfg['max_pages']<=500 or not 0<cfg['max_hours']<=24:raise ValueError('invalid catalogue budget')
    observe=cfg.get('retain_incomplete_discovery',False)
    if type(observe)is not bool:raise ValueError('invalid discovery retention mode')
    pp=root/cfg['seed_plan'];sp=root/cfg['seed_status'];plan=json.loads(pp.read_text());state=json.loads(sp.read_text())
    if (file_hash(pp)!=cfg['seed_plan_sha256']or file_hash(sp)!=cfg['seed_status_sha256']
            or state['plan_sha256']!=digest(plan)or len(plan['objects'])!=1 or state['status']!='snapshot_complete'
            or live_lease(root/'data/interim'/plan['run_id']/'_worker.lock')is not False):raise ValueError('seed binding/state/lease invalid')
    spec=plan['objects'][0];verified=state['objects'][0];seed=root/spec['path']
    if (verified['state']!='downloaded_verified'or verified['spec']!=spec or verified['sha256']!=file_hash(seed)
            or verified['bytes']!=seed.stat().st_size or spec['rights']['download']!='yes'):raise ValueError('seed raw verification invalid')
    u=urllib.parse.urlsplit(spec['url']);args=urllib.parse.parse_qs(u.query)
    if u.scheme!='https'or u.netloc!='search.worldbank.org'or u.path!='/api/v3/wds'or args.get('os')!=['0']or args.get('format')!=['json']:raise ValueError('seed public service/query invalid')
    size=int(args['rows'][0]);assert 1<=size<=1000
    total,_=parse_page(seed.read_bytes(),0,size);expected=(total+size-1)//size
    work=root/'data/interim'/run;dest=root/'data/quarantine/worldbank-documents'/run;manifest=root/'data/manifests'/run/'consumption.json';pages=[];deadline=time.monotonic()+cfg['max_hours']*3600
    def report(status,**kw):atomic_json(work/'_status.json',dict(at=now(),pid=os.getpid(),run_id=run,status=status,normalized_pages=len(pages),expected_pages=expected,metadata_items=0 if not pages else count,expected_query_hits=total,module_sha256=modulesha,config_sha256=configsha,formal_R1=0,cost=0,teacher_calls=0,**kw))
    with lease(work/'_worker.lock'):
        if dest.exists()or manifest.exists()or(work/'_catalogue.sqlite').exists():raise FileExistsError('catalogue run exists; do not restart')
        db=sqlite3.connect(work/'_catalogue.sqlite');db.executescript('CREATE TABLE records(id TEXT PRIMARY KEY,sha TEXT,payload TEXT);CREATE TABLE variants(id TEXT,sha TEXT,payload TEXT,PRIMARY KEY(id,sha));CREATE TABLE occurrences(ordinal INTEGER PRIMARY KEY,id TEXT,sha TEXT,source_path TEXT,source_sha256 TEXT,pointer TEXT);');count=0;returned=0;identity_repeats=0;changed_versions=0;totals=set()
        try:
            for number in range(min(expected,cfg['max_pages'])):
                if time.monotonic()>=deadline:report('observation_deadline_partial');return
                if number:
                    offset=number*size;query={**args,'os':[str(offset)]};url=urllib.parse.urlunsplit(u._replace(query=urllib.parse.urlencode(query,doseq=True)));subrun=f'{run}-p{number:04d}';spec={**plan['objects'][0],'url':url,'path':f'data/raw/external/worldbank-documents/{run}/page-{offset:06d}.json'};current={**plan,'run_id':subrun,'objects':[spec]};pp=work/f'_plan-{number:04d}.json';atomic_json(pp,current);worker=WorldBankDocumentsCurlQueue(root,current);report('acquiring_public_document_catalogue',active_queue=subrun)
                    while True:
                        outcome=worker.run()
                        if outcome['status']=='snapshot_complete':break
                        if any(o['state']=='blocked_access'for o in outcome['objects']):report('public_document_API_access_denied',active_queue=subrun);return
                        with sqlite3.connect((root/'data/interim'/subrun/'_queue.sqlite').resolve().as_uri()+'?mode=ro',uri=True)as qdb:
                            retry=qdb.execute("SELECT MIN(MAX(o.next_retry,s.next_retry)) FROM object o JOIN source s ON o.source_id=s.id WHERE o.state IN ('queued','retry_wait') AND o.attempts<? AND s.blocked=0",(current['max_attempts'],)).fetchone()[0]
                        if retry is None:report('page_failed_retry_budget_exhausted',active_queue=subrun);return
                        if time.monotonic()+max(0,retry-time.time())>=deadline:report('retry_exceeds_observation_deadline',active_queue=subrun);return
                        while time.time()<retry:
                            report('retry_cooldown_same_page',active_queue=subrun,next_retry_at=retry);time.sleep(min(30,max(.1,retry-time.time())))
                    verified=outcome['objects'][0]
                else:offset=0
                raw=root/spec['path'];sha=file_hash(raw)
                if verified['state']!='downloaded_verified'or sha!=verified['sha256']:raise ValueError('unverified catalogue raw response')
                advertised,records=parse_page(raw.read_bytes(),offset,size)
                totals.add(advertised)
                if advertised!=total and not observe:raise ValueError('mutable API total changed; full frozen-query coverage not proved')
                for key,row in records:
                    prior=db.execute('SELECT sha FROM records WHERE id=?',(key,)).fetchone()
                    if prior and not observe:raise ValueError('document identity repeated across pages; stable coverage not proved')
                    rowsha=digest(row);known=db.execute('SELECT 1 FROM variants WHERE id=? AND sha=?',(key,rowsha)).fetchone()
                    payload=dict(schema_version=VERSION,record_key=key,provider_record=row,source_path=spec['path'],source_sha256=sha,source_json_pointer='/documents/'+key,rights=spec['rights'],role='catalogue_metadata_quarantined_not_knowledge',formal_R1=0)
                    encoded=json.dumps(payload,ensure_ascii=False)
                    if prior:
                        identity_repeats+=1
                        if not known:changed_versions+=1
                    else:
                        db.execute('INSERT INTO records VALUES(?,?,?)',(key,rowsha,encoded));count+=1
                    db.execute('INSERT OR IGNORE INTO variants VALUES(?,?,?)',(key,rowsha,encoded))
                    returned+=1;db.execute('INSERT INTO occurrences VALUES(?,?,?,?,?,?)',(returned,key,rowsha,spec['path'],sha,payload['source_json_pointer']))
                db.commit();pages.append(dict(offset=offset,rows=len(records),advertised_total=advertised,path=spec['path'],sha256=sha,plan_path=str(pp.relative_to(root)),plan_sha256=file_hash(pp)));report('catalogue_page_consumed',returned_occurrences=returned,repeated_identity_occurrences=identity_repeats,changed_payload_versions=changed_versions)
            if len(pages)!=expected or (count!=total and not observe):report('page_budget_partial_not_complete');return
            for p,sha in [(config_path,configsha),(Path(__file__),modulesha),(transport,cfg['transport_sha256'])]+[(root/p['path'],p['sha256'])for p in pages]:
                if file_hash(p)!=sha:raise ValueError('catalogue frozen implementation/input changed')
            dest.mkdir(parents=True);out=dest/'metadata.jsonl'
            with out.open('x')as writer:
                for payload, in db.execute('SELECT payload FROM records ORDER BY id'):writer.write(payload+'\n')
            variants=dest/'changed_variants.jsonl';occurrences=dest/'occurrences.jsonl'
            with variants.open('x')as writer:
                for payload, in db.execute('SELECT variants.payload FROM variants JOIN records USING(id) WHERE variants.sha!=records.sha ORDER BY id,variants.sha'):writer.write(payload+'\n')
            with occurrences.open('x')as writer:
                for ordinal,key,rowsha,rel,rawsha,pointer in db.execute('SELECT * FROM occurrences ORDER BY ordinal'):writer.write(json.dumps(dict(ordinal=ordinal,record_key=key,provider_payload_sha256=rowsha,source_path=rel,source_sha256=rawsha,source_json_pointer=pointer),ensure_ascii=False)+'\n')
            complete=totals=={total}and count==total and identity_repeats==0 and changed_versions==0
            result=dict(schema_version=VERSION,at=now(),run_id=run,status='declared_document_catalogue_complete'if complete else'declared_offsets_consumed_coverage_not_proved',query_url=plan['objects'][0]['url'],pages=pages,normalized_pages=len(pages),expected_pages=expected,metadata_items=count,advertised_query_hits=total,observed_advertised_totals=sorted(totals),returned_occurrences=returned,repeated_identity_occurrences=identity_repeats,changed_payload_versions=changed_versions,unique_coverage_proved=complete,metadata_path=str(out.relative_to(root)),metadata_sha256=file_hash(out),changed_variants_path=str(variants.relative_to(root)),changed_variants_sha256=file_hash(variants),occurrences_path=str(occurrences.relative_to(root)),occurrences_sha256=file_hash(occurrences),config_sha256=configsha,module_sha256=modulesha,transport_sha256=cfg['transport_sha256'],formal_R1=0,formal_R3=0,formal_R4=0,cost=0,teacher_calls=0,scope='All offsets declared from the first response were consumed; first-observed unique records, all changed payload variants and every original occurrence retained separately. Duplicates/total drift prevent a unique-coverage claim. Mutable upstream is not a guaranteed historical snapshot. Discovery metadata is not agricultural relevance, acquired files, usage approval or knowledge fragments.')
            atomic_json(manifest,result);report(result['status']);return result
        except Exception as exc:report('catalogue_failed_partial',error=type(exc).__name__+': '+str(exc));raise
        finally:db.close()
