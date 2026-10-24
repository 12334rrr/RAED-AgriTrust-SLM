"""Discover current Wikimedia exports, then run a checksum-bound durable queue.

--dry-run reads only an existing local plan and never touches the network.
--discover freezes all shards of the newest completed official current export.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from raed_agritrust.acquisition import Queue, SCHEMA, UA
from raed_agritrust.data_pipeline.inventory import atomic_json, now
from raed_agritrust.data_pipeline.contract import file_hash


def discover(root, run_id, wikis, destination):
    if destination.exists():
        raise FileExistsError('Frozen plan exists; use it or a fresh run ID')
    evidence = root / 'data/interim' / run_id
    evidence.mkdir(parents=True, exist_ok=True)
    sources, objects = [], []
    discovery_requests = 0
    def get(url, name):
        nonlocal discovery_requests
        discovery_requests += 1
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40) as r:
            body = r.read(4 * 1024 * 1024 + 1)
            if len(body) > 4 * 1024 * 1024:
                raise ValueError('discovery document too large')
        path = evidence / ('_' + name)
        path.write_bytes(body)
        return body.decode('utf-8'), {'url': url, 'path': path.relative_to(root).as_posix(), 'sha256': file_hash(path), 'at': now()}
    for wiki in wikis:
        if not re.fullmatch('[a-z]{2,12}wiki', wiki):
            raise ValueError('expected Wikipedia wiki ID')
        base = f'https://dumps.wikimedia.org/other/mediawiki_content_current/{wiki}/'
        listing, listing_ref = get(base, wiki + '-releases.html')
        dates = sorted(set(re.findall(r'href="(\d{4}-\d{2}-\d{2})/"', listing)), reverse=True)
        selected = None
        for date in dates[:3]:
            url = base + date + '/xml/bzip2/'
            try:
                sums, sums_ref = get(url + 'SHA256SUMS', wiki + '-' + date + '-SHA256SUMS')
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    continue
                raise
            selected = (date, url, sums, sums_ref)
            break
        if selected is None:
            raise ValueError('No completed export SHA256SUMS')
        date, url, sums, sums_ref = selected
        index, index_ref = get(url, wiki + '-' + date + '-index.html')
        sizes = {name: int(size) for name, size in re.findall(r'<a href="([^"]+\.xml\.bz2)">.*?</a>\s+\S+\s+\S+\s+(\d+)', index)}
        source_id = 'wikimedia-current-' + wiki
        rights = dict(download='yes', index='yes', train='unknown', distill='unknown', redistribute='unknown', external_teacher='unknown')
        entries = []
        for line in sums.splitlines():
            match = re.fullmatch(r'([a-f0-9]{64})\s+\*?([A-Za-z0-9_.-]+\.xml\.bz2)', line.strip())
            if not match or match[2] not in sizes or not match[2].startswith(wiki + '-' + date + '-'):
                raise ValueError('Unknown checksum/index schema')
            sha, name = match.groups()
            entries.append(dict(object_id=name, source_id=source_id, url=url + name,
                path=f'data/raw/external/wikipedia/{wiki}/{date}/{name}',
                expected_sha256=sha, expected_bytes=sizes[name], max_bytes=sizes[name],
                format='xml.bz2', dataset=f'Wikipedia {wiki} {date} [百科原件:用途分流]',
                rights=rights, license_name='CC-BY-SA-4.0 text; exceptions excluded',
                upstream_release=date, rights_evidence_refs=['https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use'],
                checksum_evidence=sums_ref))
        if not entries or set(sizes) != {s['object_id'] for s in entries}:
            raise ValueError('Incomplete shard set')
        # Real small shard calibration, then automatically continue all other shards.
        objects.extend(sorted(entries, key=lambda e:e['expected_bytes']))
        sources.append(dict(source_id=source_id, status='eligible_for_download', languages=[wiki[:-4]],
            official_entry_url=base, release_or_revision=date, expected_objects=len(entries),
            expected_bytes=sum(e['expected_bytes'] for e in entries), rights=rights,
            review_method='official_source_checked', human_review_performed=False,
            evidence=[listing_ref,sums_ref,index_ref], obligations=['attribution via revision/history URL',
            'retain license and change notices', 'share-alike for adapted text', 'third-party text/media exceptions reviewed separately']))
    plan = dict(schema_version=SCHEMA, run_id=run_id, sources=sources, objects=objects,
        allowed_hosts=['dumps.wikimedia.org'], max_requests=200, max_attempts=3,
        max_transfer_bytes=80*2**30, expanded_max_bytes=100*2**30, reserve_bytes=80*2**30,
        timeout_seconds=90, min_interval_seconds=2, spend_cap=0, discovery_network_requests=discovery_requests)
    if sum(o['max_bytes'] for o in objects) > plan['max_transfer_bytes']:
        raise ValueError('Full shard set exceeds configured transfer budget')
    atomic_json(destination, plan)
    return plan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, default=ROOT)
    ap.add_argument('--plan', required=True, type=Path)
    ap.add_argument('--run-id', default='global-wikimedia-20261024-01')
    ap.add_argument('--wikis', nargs='+', default=['zhwiki','enwiki'])
    modes = ap.add_mutually_exclusive_group(required=True)
    modes.add_argument('--discover', action='store_true')
    modes.add_argument('--dry-run', action='store_true')
    modes.add_argument('--run', action='store_true')
    args = ap.parse_args(argv)
    if args.discover:
        plan = discover(args.root, args.run_id, args.wikis, args.plan)
        result = Queue(args.root, plan).dry_run()
        result['mode'] = 'discovered'
        result['network_requests'] = plan['discovery_network_requests']
    else:
        queue = Queue(args.root, json.loads(args.plan.read_text()))
        result = queue.dry_run() if args.dry_run else queue.run()
        if not args.dry_run:
            result = {k:v for k,v in result.items() if k!='objects'}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
