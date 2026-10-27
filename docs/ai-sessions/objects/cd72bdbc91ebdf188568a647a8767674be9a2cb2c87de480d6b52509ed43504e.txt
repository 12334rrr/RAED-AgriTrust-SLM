"""Harvest documented public Figshare OAI metadata into quarantine.

No account endpoint, authentication, data-file transfer or usage grant. Each
response is acquired through the existing verified/registered asset queue.
"""
from collections import Counter
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import urllib.parse
import xml.etree.ElementTree as ET

from .acquisition import Queue, SCHEMA, lease
from .data_pipeline.contract import digest, file_hash
from .data_pipeline.inventory import atomic_json, now
from .dashboard.acquisition import live_lease

VERSION = 'figshare-public-oai-quarantine-v3'
BASE = 'https://api.figshare.com/v2/oai'
NS = {'o': 'http://www.openarchives.org/OAI/2.0/',
      'dc': 'http://purl.org/dc/elements/1.1/'}
RIGHTS = {p: ('yes' if p == 'download' else 'unknown') for p in
          ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')}


def request_url(verb, *, token=None, selected_set=None, until=None):
    if verb not in ('ListSets', 'ListRecords'):
        raise ValueError('only public OAI list verbs are supported')
    args = {'verb': verb}
    if token is not None:
        if not token or len(token) > 4096 or any(ord(c) < 32 for c in token):
            raise ValueError('invalid opaque OAI resumption token')
        args['resumptionToken'] = token
    elif verb == 'ListRecords':
        if not selected_set or len(selected_set) > 200:
            raise ValueError('record harvest requires a frozen selected set')
        args.update(metadataPrefix='oai_dc', set=selected_set)
        if until: args['until'] = until
    return BASE + '?' + urllib.parse.urlencode(args)


def parse_response(body, verb, selected_set=None):
    if len(body) > 16 * 2**20 or re.search(br'<!\s*(?:DOCTYPE|ENTITY)', body, re.I):
        raise ValueError('unsafe or over-budget OAI XML')
    root = ET.fromstring(body)
    if root.tag != '{' + NS['o'] + '}OAI-PMH':
        raise ValueError('unexpected OAI root namespace')
    request = root.find('o:request', NS)
    if request is None or (request.text or '').strip().rstrip('/') != BASE or request.get('verb') != verb:
        raise ValueError('response is not the requested public OAI service/verb')
    errors = root.findall('o:error', NS)
    if errors:
        # noRecordsMatch is a legitimate empty selected partition, not a failure
        # or permission to broaden the query or restart expired tokens.
        if verb == 'ListRecords' and len(errors) == 1 and errors[0].get('code') == 'noRecordsMatch':
            return [], None, {'empty_partition': True}
        raise ValueError('OAI protocol error: ' + ','.join(e.get('code', 'unknown') for e in errors))
    container = root.find('o:' + verb, NS)
    if container is None: raise ValueError('missing OAI list container')
    rows = []
    if verb == 'ListSets':
        for node in container.findall('o:set', NS):
            spec, name = node.findtext('o:setSpec', namespaces=NS), node.findtext('o:setName', namespaces=NS)
            if not spec or not name or len(spec) > 200: raise ValueError('invalid OAI set identity')
            rows.append({'identifier': spec, 'name': name})
    else:
        if not selected_set: raise ValueError('selected set required for record validation')
        for node in container.findall('o:record', NS):
            header = node.find('o:header', NS)
            if header is None: raise ValueError('missing OAI record header')
            identifier = header.findtext('o:identifier', namespaces=NS)
            stamp = header.findtext('o:datestamp', namespaces=NS)
            sets = [n.text for n in header.findall('o:setSpec', NS)]
            if not re.fullmatch(r'oai:figshare\.com:article/\d+', identifier or '') or not stamp:
                raise ValueError('unknown OAI article identity/date')
            if selected_set not in sets: raise ValueError('record outside frozen selected OAI set')
            deleted = header.get('status') == 'deleted'
            fields = {}
            for field in node.findall('o:metadata/*/*', NS):
                if not field.tag.startswith('{' + NS['dc'] + '}'):
                    raise ValueError('unexpected Dublin Core field namespace')
                key = field.tag.split('}', 1)[1]
                fields.setdefault(key, []).append(''.join(field.itertext()))
            if not deleted and not fields: raise ValueError('active OAI record lacks metadata')
            rows.append(dict(identifier=identifier, datestamp=stamp, sets=sets,
                             deleted=deleted, fields=fields))
    resume = container.find('o:resumptionToken', NS)
    token = None if resume is None else (resume.text or '').strip() or None
    attrs = {} if resume is None else dict(resume.attrib)
    if token: request_url(verb, token=token)  # validate as opaque data, never a URL
    return rows, token, attrs


def harvest(root, config_path, run_id):
    root = Path(root).resolve(); config_path = Path(config_path).resolve()
    if not config_path.is_relative_to(root) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,80}', run_id):
        raise ValueError('invalid local config or run ID')
    cfg = json.loads(config_path.read_text()); verb = cfg['verb']
    if not 1 <= cfg['max_pages'] <= 1000: raise ValueError('invalid page budget')
    new_budget = cfg.get('max_new_pages')
    if new_budget is not None and (type(new_budget) is not int or not 1 <= new_budget <= 1000):
        raise ValueError('invalid new-page budget')
    # Each sequential page is spaced independently of Queue's per-queue host state.
    if cfg.get('min_interval_seconds', 0) < 1.1: raise ValueError('public API spacing must exceed one second')
    request_url(verb, selected_set=cfg.get('selected_set'), until=cfg.get('until'))
    work = root/'data/interim'/run_id; destination = root/'data/quarantine/figshare-oai'/run_id
    manifest = root/'data/manifests'/run_id/'consumption.json'
    module_sha, config_sha = file_hash(Path(__file__)), file_hash(config_path)
    pages = []; seen_tokens = set(); token = None; repeated = 0
    deadline=time.monotonic()+cfg.get('max_hours',6)*3600
    recovered={}
    if cfg.get('recovery'):
        recovery=cfg['recovery'];prior=recovery['run_id']
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,80}',prior)or prior==run_id:raise ValueError('invalid prior recovery run')
        previous=root/'data/interim'/prior
        if live_lease(previous/'_worker.lock')is not False:raise ValueError('cannot recover a live/unresolved OAI parent')
        prior_cfg=root/recovery['config_path']
        if not prior_cfg.resolve().is_relative_to(root)or file_hash(prior_cfg)!=recovery['config_sha256']:raise ValueError('prior OAI config changed')
        old=json.loads(prior_cfg.read_text())
        if any(old.get(key)!=cfg.get(key)for key in ('verb','selected_set','until')):raise ValueError('recovery changed the selected metadata partition')
        for pp in sorted(previous.glob('_plan-*.json')):
            number=int(pp.stem.rsplit('-',1)[1]);plan=json.loads(pp.read_text())
            if live_lease(root/'data/interim'/plan['run_id']/'_worker.lock')is not False:raise ValueError('cannot recover a live/unresolved page queue')
            state_path=root/'data/interim'/plan['run_id']/'_status.json'
            state=json.loads(state_path.read_text())
            if state['plan_sha256']!=digest(plan):raise ValueError('prior page queue binding changed')
            if any(o['state']=='blocked_access'for o in state['objects']):raise ValueError('prior public API access denial cannot be bypassed')
            recovered[number]=(plan,pp,state_path,state_path.read_bytes())
        if set(recovered)!=set(range(len(recovered))):raise ValueError('prior OAI page sequence has gaps')
        if len(recovered)>100000:raise ValueError('recovery exceeds local replay budget')
    # Legacy configs retain their old total-page limit. Explicit v3 configs
    # budget new pages separately, so a fully consumed old budget can advance.
    total_budget = len(recovered)+new_budget if new_budget is not None else cfg['max_pages']

    def status(state, **extra):
        atomic_json(work/'_status.json', dict(at=now(), run_id=run_id, pid=os.getpid(),
                    status=state, verb=verb, pages_completed=len(pages), config_sha256=config_sha,
                    module_sha256=module_sha, cost=0, teacher_calls=0, formal_R1=0, **extra))

    with lease(work/'_worker.lock'):
        if manifest.exists() or destination.exists() or (work/'_records.sqlite').exists():
            raise FileExistsError('immutable/partial OAI harvest exists; do not restart it')
        database = sqlite3.connect(work/'_records.sqlite')
        database.execute('CREATE TABLE records(id TEXT PRIMARY KEY,sha TEXT,payload TEXT)')
        try:
            for page in range(total_budget):
                if time.monotonic()>=deadline:
                    status('observation_deadline_partial_not_complete');return
                url = request_url(verb, token=token, selected_set=cfg.get('selected_set'), until=cfg.get('until'))
                source_id = 'figshare-public-oai-api'
                subrun = f'{run_id}-page-{page:04d}'
                spec = dict(object_id=f'page-{page:04d}', source_id=source_id, url=url,
                            path=f'data/raw/external/figshare/{run_id}/page-{page:04d}.xml',
                            format='xml', max_bytes=16*2**20, expected_bytes=None, expected_sha256=None,
                            dataset='Figshare公开OAI元数据[隔离:非知识正文/下游用途未审]', rights=RIGHTS)
                plan = dict(schema_version=SCHEMA, run_id=subrun, spend_cap=0,
                    sources=[dict(source_id=source_id, official_entry_url='https://docs.figshare.com/v2/',
                        status='eligible_for_download', review_method='official_public_metadata_API_checked',
                        human_review_performed=False)], objects=[spec], allowed_hosts=['api.figshare.com'],
                    max_requests=2, max_attempts=2, max_transfer_bytes=16*2**20,
                    expanded_max_bytes=16*2**20, reserve_bytes=cfg['reserve_bytes'],
                    timeout_seconds=35, min_interval_seconds=cfg['min_interval_seconds'])
                plan_path = work/f'_plan-{page:04d}.json'
                prior_snapshot=None
                if page in recovered:
                    old,original_plan,old_state,state_bytes=recovered[page]
                    if (old['allowed_hosts']!=['api.figshare.com']or len(old['objects'])!=1
                            or old['objects'][0]['url']!=url):raise ValueError('prior page does not match replayed cursor')
                    plan=old;spec=plan['objects'][0];subrun=plan['run_id']
                    snapshot=work/f'_prior-status-{page:04d}.json';snapshot.write_bytes(state_bytes)
                    prior_snapshot=dict(path=str(snapshot.relative_to(root)),sha256=file_hash(snapshot),
                                        original_plan=str(original_plan.relative_to(root)),original_plan_sha256=file_hash(original_plan))
                atomic_json(plan_path, plan)
                status('acquiring_public_metadata', active_queue=subrun)
                worker=Queue(root,plan)
                while True:
                    queue=worker.run()
                    if queue['status']=='snapshot_complete':break
                    if any(o['state']=='blocked_access'for o in queue['objects']):
                        status('public_API_access_denied',active_queue=subrun);return
                    qp=root/'data/interim'/subrun/'_queue.sqlite'
                    with sqlite3.connect(qp.resolve().as_uri()+'?mode=ro',uri=True)as qdb:
                        next_retry=qdb.execute("SELECT MIN(MAX(o.next_retry,s.next_retry)) FROM object o JOIN source s ON o.source_id=s.id WHERE o.state IN ('queued','retry_wait') AND o.attempts<? AND s.blocked=0",(plan['max_attempts'],)).fetchone()[0]
                    if next_retry is None:
                        status('page_not_complete_retry_budget_exhausted',active_queue=subrun,observed_queue_status=queue['status']);return
                    if time.monotonic()+max(0,next_retry-time.time())>=deadline:
                        status('observation_deadline_same_page_retained',active_queue=subrun,next_retry_at=next_retry);return
                    while time.time()<next_retry:
                        status('retry_cooldown_same_page',active_queue=subrun,next_retry_at=next_retry)
                        time.sleep(min(30,max(.1,next_retry-time.time())))
                raw = root/spec['path']; sha = file_hash(raw)
                verified = next(o for o in queue['objects'] if o['id'] == spec['object_id'])
                if verified['state'] != 'downloaded_verified' or sha != verified['sha256']:
                    raise ValueError('OAI raw response not verified')
                rows, next_token, attrs = parse_response(raw.read_bytes(), verb, cfg.get('selected_set'))
                for row in rows:
                    identity, row_sha = row['identifier'], digest(row)
                    prior = database.execute('SELECT sha FROM records WHERE id=?', (identity,)).fetchone()
                    if prior:
                        if prior[0] != row_sha: raise ValueError('OAI identity changed during harvest')
                        repeated += 1;continue
                    row.update(source_path=spec['path'], source_sha256=sha, rights=RIGHTS,
                               role='public_catalog_metadata_quarantined_not_knowledge', formal_R1=0)
                    database.execute('INSERT INTO records VALUES(?,?,?)', (identity, row_sha, json.dumps(row, ensure_ascii=False)))
                database.commit()
                pages.append(dict(path=spec['path'], sha256=sha, rows=len(rows), pagination=attrs,
                                  request_url=url, plan_path=str(plan_path.relative_to(root)), plan_sha256=file_hash(plan_path),
                                  recovery_prior_state=prior_snapshot))
                status('page_consumed', distinct_identifiers=database.execute('SELECT COUNT(*) FROM records').fetchone()[0])
                if not next_token: break
                if next_token in seen_tokens: raise ValueError('OAI pagination token cycle')
                seen_tokens.add(next_token);token=next_token
                # Verified replay makes no HTTP request; throttling it would
                # waste the provider's expiring cursor lifetime. Actual queue
                # requests still obey their own interval/cooldown gates.
                if page not in recovered or queue['status']!='snapshot_complete':
                    time.sleep(cfg['min_interval_seconds'])
            else:
                status('page_budget_partial_not_complete');return
            if file_hash(config_path)!=config_sha or file_hash(Path(__file__))!=module_sha:
                raise ValueError('OAI implementation/config changed during harvest')
            reported_sizes={int(ref['pagination']['completeListSize']) for ref in pages
                            if ref['pagination'].get('completeListSize') not in (None,'')}
            observed=database.execute('SELECT COUNT(*) FROM records').fetchone()[0]
            if reported_sizes and reported_sizes!={observed}:
                raise ValueError('OAI advertised complete count differs from unique observed identifiers')
            for ref in pages:
                if file_hash(root/ref['path'])!=ref['sha256']:raise ValueError('OAI frozen response changed')
            destination.mkdir(parents=True); output=destination/'metadata.jsonl'; counts=Counter(); matches=[]
            with output.open('x') as writer:
                for payload, in database.execute('SELECT payload FROM records ORDER BY id'):
                    row=json.loads(payload);writer.write(payload+'\n');counts['distinct_identifiers']+=1
                    counts['deleted_records']+=bool(row.get('deleted'));counts['active_records']+=not row.get('deleted',False)
                    if verb=='ListSets' and any(term.casefold() in row['name'].casefold() for term in cfg.get('match_set_names',[])):
                        matches.append({k:row[k]for k in ('identifier','name','source_path','source_sha256')})
            result=dict(schema_version=VERSION,at=now(),run_id=run_id,status='declared_metadata_harvest_complete',
                        verb=verb,selected_set=cfg.get('selected_set'),until=cfg.get('until'),pages=pages,
                        counts=dict(counts),repeated_identical_rows=repeated,matched_sets=matches,
                        advertised_complete_sizes=sorted(reported_sizes),
                        recovery_from=cfg.get('recovery'),
                        replayed_pages=len(recovered),max_new_pages=new_budget,
                        metadata_path=str(output.relative_to(root)),metadata_sha256=file_hash(output),
                        config_sha256=config_sha,module_sha256=module_sha,formal_R1=0,formal_R3=0,formal_R4=0,
                        scope='All returned pages through terminal resumption token in this declared public metadata partition. '
                              'Not data files, worldwide agriculture exhaustion, source-purpose approval, factual qualification, '
                              'or a guarantee that mutable remote metadata never changed outside observed identities.')
            atomic_json(manifest,result);status('declared_metadata_harvest_complete',counts=dict(counts))
            return result
        except Exception as exc:
            status('metadata_harvest_failed',error=type(exc).__name__+': '+str(exc));raise
        finally: database.close()
