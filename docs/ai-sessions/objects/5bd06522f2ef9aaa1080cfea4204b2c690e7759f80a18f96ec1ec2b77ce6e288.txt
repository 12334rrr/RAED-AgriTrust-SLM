"""Resolve AGRIS identifiers missing from the older inventory using a dated official inventory."""
import argparse
from collections import Counter
from hashlib import md5
import json
from pathlib import Path
import re

import locate_agris_pmc_originals as locate

from raed_agritrust.acquisition import Queue, SCHEMA, lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT, INTERIM = locate.ROOT, locate.INTERIM
HOST = 'pmc-oa-opendata.s3.amazonaws.com'
FOLDER = 'inventory-reports/pmc-oa-opendata/metadata/'
ENTRY = 'https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/'
DISCOVERY = 'agris-pmc-discovery-20261203-01'
VERSION_MISSING = 'requires_newer_s3_inventory_or_version_lookup'


def object_plan(run, source, assets):
    rights = dict.fromkeys(('index', 'train', 'distill', 'redistribute', 'external_teacher'), 'unknown')
    rights['download'] = 'yes'
    objects = [dict(object_id=Path(key).name, source_id=source, url=f'https://{HOST}/{key}',
                    path=f'data/raw/external/pmc/{run}/{Path(key).name}', expected_bytes=length,
                    max_bytes=length or 256 * 1024, expected_md5=checksum, expected_sha256=None, format=kind,
                    dataset='PMC 官方 S3 版本清单[非知识正文]', rights=rights)
               for key, length, checksum, kind in assets]
    return dict(schema_version=SCHEMA, run_id=run, spend_cap=0, allowed_hosts=[HOST],
                sources=[dict(source_id=source, official_entry_url=ENTRY, status='eligible_for_download',
                              review_method='official_source_checked', human_review_performed=False,
                              expected_objects=len(objects), license_scope='official metadata inventory only')],
                objects=objects, max_requests=max(6, len(objects) * 4), max_attempts=4,
                max_transfer_bytes=2 * sum(obj['max_bytes'] for obj in objects), expanded_max_bytes=2**31,
                reserve_bytes=80 * 2**30, timeout_seconds=90, min_interval_seconds=1)


def download(plan):
    run = INTERIM / plan['run_id']
    plan_file = run / '_official-inventory-plan.json'
    status_path = run / '_status.json'
    if plan_file.is_file() and locate.read(plan_file) != plan:
        raise ValueError('inventory plan differs on restart')
    if not plan_file.is_file():
        atomic_json(plan_file, plan)
    status = locate.read(status_path) if status_path.is_file() else {}
    if status.get('status') != 'snapshot_complete':
        status = Queue(ROOT, plan).run()
    if status['status'] != 'snapshot_complete':
        raise RuntimeError('official inventory download incomplete')
    verified = {row['id']: row for row in status['objects']}
    refs = []
    for obj in plan['objects']:
        acquired = verified[obj['object_id']]
        source = binding(ROOT, ROOT / obj['path'])
        if (acquired['state'] != 'downloaded_verified' or acquired['spec'] != obj
                or acquired['sha256'] != source['sha256']):
            raise ValueError('official inventory object failed its frozen receipt')
        refs.append(source)
    return refs, [binding(ROOT, status_path), binding(ROOT, plan_file)]


def inventory(day, run):
    base = FOLDER + day + 'T01-00Z/'
    source = 'pmc-official-metadata-inventory'
    header, receipts = download(object_plan(run + '-header', source,
                                [(base + 'manifest.json', None, None, 'json'),
                                 (base + 'manifest.checksum', None, None, 'text')]))
    manifest, checksum = [ROOT / ref['path'] for ref in header]
    expected = checksum.read_text().strip()
    if md5(manifest.read_bytes(), usedforsecurity=False).hexdigest() != expected:
        raise ValueError('published AWS inventory manifest checksum differs')
    payload = locate.read(manifest)
    if payload['fileSchema'] != 'Bucket, Key, LastModifiedDate, ETag' or payload['fileFormat'] != 'CSV':
        raise ValueError('unsupported official metadata inventory schema')
    assets = []
    for asset in payload['files']:
        key, length, checksum = asset['key'], asset['size'], asset['MD5checksum']
        if (not re.fullmatch(re.escape(FOLDER) + r'data/[a-f0-9-]{36}\.csv\.gz', key)
                or type(length) is not int or not 0 < length <= 128 * 2**20
                or not re.fullmatch('[a-f0-9]{32}', checksum)):
            raise ValueError('inventory manifest contains an unknown shard identity')
        assets.append((key, length, checksum, 'gzip'))
    if not assets or len({row[0] for row in assets}) != len(assets):
        raise ValueError('empty or overlapping official inventory')
    shards, shard_receipts = download(object_plan(run + '-shards', source, assets))
    return shards, [*header, *receipts, *shard_receipts]


def build(out, run, day):
    original = locate.OUTPUT / DISCOVERY / 'manifest.json'
    source, = (ref for ref in locate.read(original)['outputs'] if Path(ref['path']).name == 'doi-decisions.jsonl')
    verify_binding(ROOT, source)
    pending = {}
    with (ROOT / source['path']).open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['state'] != VERSION_MISSING:
                continue
            match = locate.PMCID.fullmatch(row['pmcids'][0]) if len(row['pmcids']) == 1 else None
            if not match or match[1] in pending:
                raise ValueError('ambiguous record in the missing-version queue')
            pending[match[1]] = row
    shards, receipts = inventory(day, run)
    versions = locate.select_versions(set(pending), [ROOT / shard['path'] for shard in shards])
    counts = Counter()
    decisions = out / 'doi-decisions.jsonl'
    with decisions.open('w', encoding='utf-8') as stream:
        for pid, old in pending.items():
            state = 'official_version_awaiting_article_permission_check' if pid in versions else VERSION_MISSING
            counts[state] += 1
            stream.write(json.dumps(dict(old, state=state)) + '\n')
    version_path = out / 'versions.json'
    atomic_json(version_path, dict(selected_versions=versions, inventory_day=day))
    summary = dict(at=now(), parent=DISCOVERY, inventory_day=day, considered=len(pending), counts=dict(counts),
                   inventory_parts=len(shards), formal_R1_qualified=0)
    atomic_json(out / 'report.json', summary)
    refs = [binding(ROOT, Path(__file__)), binding(ROOT, original), source, *shards, *receipts]
    for ref in refs:
        verify_binding(ROOT, ref)
    atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=[binding(ROOT, p) for p in
                (version_path, decisions, out / 'report.json')]))
    print(json.dumps(summary), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--day', required=True)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', args.day) or not re.fullmatch('[a-z0-9-]{3,60}', args.run_id):
        parser.error('invalid inventory date or run ID')
    out = locate.OUTPUT / args.run_id
    with lease(out / 'worker.lock'):
        if not (out / 'manifest.json').is_file():
            build(out, args.run_id, args.day)


if __name__ == '__main__':
    main()
