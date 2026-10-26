"""Acquire one declared GOV.UK taxonomy partition through its public APIs.

Freeze search pages, then Content API windows. This does not claim an immutable
remote search snapshot or worldwide coverage. All projected text is quarantined.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode, urlsplit
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from raed_agritrust.acquisition import Queue, UA, lease
from raed_agritrust.data_pipeline.contract import digest, file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.govuk_content import content_path, project, search_paths


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config', required=True, type=Path)
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--max-hours', type=float, default=24)
    args = ap.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,65}', args.run_id) or not 0 < args.max_hours <= 24:
        ap.error('invalid run ID or observation limit')
    cfg = json.loads(args.config.read_text())
    work = ROOT / 'data/interim' / args.run_id
    raw = ROOT / 'data/raw/external/govuk' / args.run_id
    destination = ROOT / 'data/quarantine/govuk' / args.run_id
    deadline = time.monotonic() + args.max_hours * 3600
    robots_ref = ROOT / cfg['robots_evidence']['path']
    assert file_hash(robots_ref) == cfg['robots_evidence']['sha256']
    robots = RobotFileParser(); robots.parse(robots_ref.read_text().splitlines())
    topic = content_path(cfg['topic_path'])
    queues = []; normalized = []; search_refs = []; skipped = []; totals = []

    def report(state, **extra):
        atomic_json(work / '_status.json', dict(at=now(), pid=os.getpid(), run_id=args.run_id,
                    status=state, config_sha256=file_hash(args.config), completed_queues=queues,
                    normalized_windows=normalized, search_pages=search_refs, advertised_totals=totals,
                    skipped=skipped, formal_R1=0, formal_R3=0, formal_R4=0, cost=0, teacher_calls=0, **extra))

    def object_spec(url, name, kind='json'):
        assert urlsplit(url).hostname == 'www.gov.uk' and robots.can_fetch(UA, url)
        return dict(object_id=name, source_id='govuk-food-farming', url=url,
                    path=str((raw / name).relative_to(ROOT)), format=kind,
                    max_bytes=8*1024*1024, dashboard_adapter='file_asset',
                    dataset='GOV.UK Food and farming [隔离:逐篇许可/地域/时效待审]',
                    license_name='OGL v3 general website grant; document exceptions unreviewed',
                    rights={key: ('yes' if key == 'download' else 'unknown') for key in
                            ('download','index','train','distill','redistribute','external_teacher')},
                    rights_evidence_refs=['https://www.gov.uk/help/reuse-govuk-content',
                                          'https://www.gov.uk/help/terms-conditions'],
                    upstream_release=cfg['retrieved_at'])

    def run_queue(name, objects):
        run = args.run_id + '-' + name
        plan = dict(schema_version='public-acquisition-queue-v1', run_id=run, spend_cap=0,
                    allowed_hosts=['www.gov.uk'], sources=[dict(source_id='govuk-food-farming')],
                    objects=objects, max_attempts=3, max_requests=max(10, len(objects)*4),
                    max_transfer_bytes=max(16*1024*1024, len(objects)*8*1024*1024),
                    expanded_max_bytes=16*1024*1024, reserve_bytes=cfg['reserve_bytes'],
                    min_interval_seconds=cfg['min_interval_seconds'], timeout_seconds=30)
        path = work / ('_plan-' + name + '.json')
        if path.exists():
            assert json.loads(path.read_text()) == plan, 'frozen plan changed; use fresh run ID'
        else:
            atomic_json(path, plan)
        queue = Queue(ROOT, plan)
        while True:
            report('acquiring_partition', active_queue=run)
            state = queue.run()
            blocked = any(o['state'] == 'blocked_access' for o in state['objects'])
            if blocked:
                raise RuntimeError('GOV.UK denied access; source stopped without bypass')
            if state['status'] == 'blocked_by_resource':
                raise RuntimeError('acquisition resource boundary reached')
            pending = [o for o in state['objects'] if o['state'] in ('queued','retry_wait') and o['attempts'] < 3]
            if not pending:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError('observation deadline; durable queue retained')
            time.sleep(15)
        queues.append(dict(run_id=run, plan=str(path.relative_to(ROOT)), plan_sha256=file_hash(path),
                           status=state['status'], verified=state['verified_objects'], objects=len(objects)))
        return state

    with lease(work / '_supervisor.lock'):
        if (ROOT/'data/manifests'/args.run_id/'consumption.json').exists():
            raise FileExistsError('completed topic consumption is immutable')
        try:
            bootstrap = [object_spec('https://www.gov.uk/api/content'+topic, 'topic.json'),
                         object_spec('https://www.gov.uk/help/reuse-govuk-content', 'reuse.html', 'html'),
                         object_spec('https://www.gov.uk/help/terms-conditions', 'terms.html', 'html')]
            first = run_queue('bootstrap', bootstrap)
            if first['verified_objects'] != len(bootstrap):
                raise RuntimeError('topic or permission evidence not available')
            taxon = json.loads((raw/'topic.json').read_text())
            assert taxon['base_path'] == topic and taxon['document_type'] == 'taxon'
            found = set(); start = 0
            while True:
                query = urlencode(dict(filter_part_of_taxonomy_tree=taxon['content_id'], count=1000, start=start,
                                       fields='title,description,link,content_id,content_store_document_type,public_timestamp'))
                obj = object_spec('https://www.gov.uk/api/search.json?'+query, f'search-{start:06}.json')
                state = run_queue(f'search-{start//1000:03}', [obj])
                if state['verified_objects'] != 1:
                    raise RuntimeError('taxonomy search pagination incomplete')
                page = json.loads((ROOT/obj['path']).read_text()); total = page['total']; totals.append(total)
                if not isinstance(total, int) or total < 0 or len(page['results']) > 1000:
                    raise ValueError('unexpected search response')
                search_refs.append(dict(path=obj['path'], sha256=file_hash(ROOT/obj['path']), start=start,
                                        results=len(page['results']), advertised_total=total))
                found.update(search_paths(page))
                start += 1000
                if start >= total or start >= cfg['max_search_results']:
                    break
                if not page['results']:
                    raise RuntimeError('empty page before advertised end')
            selected = sorted(found)[:cfg['max_content_pages']]
            atomic_json(work/'_selected-paths.json', dict(taxon_id=taxon['content_id'], paths=selected,
                        all_discovered_unique_paths=len(found), advertised_totals=totals,
                        search_pages=search_refs, scope='live paginated taxonomy search; not a frozen server snapshot'))
            for start in range(0, len(selected), cfg['window_size']):
                if time.monotonic() >= deadline:
                    raise TimeoutError('observation deadline; completed windows retained')
                window = start//cfg['window_size']+1
                paths = selected[start:start+cfg['window_size']]
                objects = [object_spec('https://www.gov.uk/api/content'+path, digest(path)+'.json') for path in paths]
                state = run_queue(f'content-{window:03}', objects)
                verified = {o['id']: o for o in state['objects'] if o['state']=='downloaded_verified'}
                records = []; errors = []
                for path, obj in zip(paths, objects):
                    if obj['object_id'] not in verified:
                        errors.append(dict(path=path, reason='asset_not_verified')); continue
                    payload = json.loads((ROOT/obj['path']).read_text())
                    try:
                        records.append(project(payload, requested_path=path, source_path=obj['path'],
                                               source_sha256=verified[obj['object_id']]['sha256']))
                    except (ValueError, KeyError, TypeError) as exc:
                        errors.append(dict(path=path, reason=type(exc).__name__+': '+str(exc)))
                output = destination/f'window-{window:03}.jsonl'; output.parent.mkdir(parents=True, exist_ok=True)
                if output.exists():
                    raise FileExistsError('normalized window exists; explicit recovery required')
                temporary = work/f'_window-{window:03}.jsonl'
                with temporary.open('w') as writer:
                    for row in records:
                        writer.write(json.dumps(row, ensure_ascii=False)+'\n')
                temporary.rename(output)
                normalized.append(dict(window=window, path=str(output.relative_to(ROOT)), sha256=file_hash(output),
                                  records=len(records), body_records=sum(bool(r['text']) for r in records),
                                  characters=sum(len(r['text']) for r in records), errors=errors))
                report('window_normalized_quarantined', unique_paths_selected=len(selected))
            result = dict(schema_version='govuk-topic-consumption-v1', at=now(), run_id=args.run_id,
                          status='declared_partition_processed_quarantined', topic_path=topic,
                          taxonomy_id=taxon['content_id'], selected_paths=len(selected),
                          all_discovered_unique_paths=len(found), advertised_totals=totals, search_pages=search_refs,
                          completed_queues=queues, normalized_windows=normalized,
                          records=sum(w['records'] for w in normalized),
                          body_records=sum(w['body_records'] for w in normalized),
                          config_path=str(args.config), config_sha256=file_hash(args.config),
                          parser_sha256=file_hash(ROOT/'src/raed_agritrust/govuk_content.py'),
                          formal_R1=0, formal_R3=0, formal_R4=0, cost=0, teacher_calls=0,
                          scope='One live taxonomy partition, pagination may shift; attachments/external sites excluded. '
                                'All downstream purposes, third-party scope, safety, global near duplicates and quality unapproved.')
            atomic_json(ROOT/'data/manifests'/args.run_id/'consumption.json', result)
            report('declared_partition_processed_quarantined')
        except Exception as exc:
            report('stopped_with_evidence', error=type(exc).__name__+': '+str(exc))
            raise


if __name__ == '__main__':
    main()
