"""Replay incomplete AGRIS-linked originals using fresh official S3 metadata evidence."""
import argparse
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import locate_agris_pmc_originals as discovery
import run_agris_pmc_originals as original

from raed_agritrust.acquisition import Redirect, UA, checked_url, lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ROOT, INTERIM = discovery.ROOT, discovery.INTERIM
HOST = 'pmc-oa-opendata.s3.amazonaws.com'
DISCOVERY = 'agris-pmc-discovery-20261203-01'
METADATA = re.compile(r'PMC(\d+)\.(\d+)\.metadata\Z')
ARTICLE = re.compile(r'PMC(\d+)\.(\d+)\.xml\Z')
ETAG = re.compile(r'"([0-9a-f]{32})"\Z')


def incomplete_sources(batches, refs):
    targets = {}
    for batch in batches:
        manifest = INTERIM / batch / '_manifest.json'
        refs.append(binding(ROOT, manifest))
        for ref in discovery.read(manifest)['inputs'] + discovery.read(manifest)['outputs']:
            verify_binding(ROOT, ref)
        metadata_path = INTERIM / (batch + '-metadata') / '_status.json'
        xml_path = INTERIM / (batch + '-fulltext') / '_status.json'
        refs.append(binding(ROOT, metadata_path))
        metadata = {item['id']: item for item in discovery.read(metadata_path)['objects']}
        if xml_path.is_file():
            refs.append(binding(ROOT, xml_path))
            missing_xml = {item['id'].removesuffix('.xml') + '.metadata'
                           for item in discovery.read(xml_path)['objects']
                           if item['state'] != 'downloaded_verified' and ARTICLE.fullmatch(item['id'])}
            if missing_xml - metadata.keys():
                raise ValueError('a failed original has no matching metadata version')
        else:
            missing_xml = set()
        for key, item in metadata.items():
            if item['state'] == 'downloaded_verified' and key not in missing_xml:
                continue
            match = METADATA.fullmatch(key)
            if not match:
                raise ValueError('unexpected PMC metadata identifier')
            pid, version = match[1], int(match[2])
            object_key = f'metadata/PMC{pid}.{version}.json'
            url = f'https://{HOST}/{object_key}'
            if item['spec']['url'] != url or pid in targets:
                raise ValueError('metadata recovery had conflicting or unexpected acquisition identity')
            targets[pid] = dict(version=version, metadata_key=object_key, url=url, previous_batch=batch,
                                previous_md5=item['spec']['expected_md5'],
                                failure='original_not_verified' if key in missing_xml else item['error'])
    return targets


def fetch_head(opener, target):
    url = target['url']
    request = Request(url, method='HEAD', headers={'User-Agent': UA, 'Accept-Encoding': 'identity'})
    try:
        with opener.open(request, timeout=45) as response:
            if response.status != 200 or checked_url(response.geturl(), [HOST]) != url:
                raise ValueError('unexpected metadata HEAD status or key')
            checksum = ETAG.fullmatch(response.headers.get('ETag', ''))
            modified = response.headers.get('Last-Modified')
            size = int(response.headers['Content-Length'])
            if not checksum or modified is None or not 0 < size <= 2**20:
                raise ValueError('official metadata HEAD lacks exact whole-object evidence')
            parsedate_to_datetime(modified)
            return dict(target, status='verified_headers', last_modified=modified,
                        metadata_md5=checksum[1], bytes=size, observed_at=now())
    except HTTPError as error:
        if error.code not in (403, 404):
            raise
        return dict(target, status='version_unavailable', http_status=error.code, observed_at=now())


def run(work, batches):
    source = discovery.OUTPUT / DISCOVERY / 'manifest.json'
    decisions, = (ref for ref in discovery.read(source)['outputs'] if Path(ref['path']).name == 'doi-decisions.jsonl')
    refs = [binding(ROOT, Path(__file__)), binding(ROOT, Path(original.__file__)), binding(ROOT, source), decisions]
    frozen = work / '_inputs.json'
    targets = incomplete_sources(batches, refs)
    for ref in refs:
        verify_binding(ROOT, ref)
    original.acquire_pmc.frozen(frozen, dict(inputs=refs, batches=batches, targets=targets))
    opener = build_opener(Redirect([HOST]))
    observations, versions, counts = [], {}, Counter()
    for pid, target in sorted(targets.items()):
        snapshot = work / f'_head-PMC{pid}.json'
        if not snapshot.is_file():
            atomic_json(snapshot, fetch_head(opener, target))
        observed = discovery.read(snapshot)
        if any(observed.get(key) != val for key, val in target.items()):
            raise ValueError('refreshed header does not match frozen original recovery identity')
        observations.append(binding(ROOT, snapshot))
        if observed['status'] == 'verified_headers':
            versions[pid] = {key: observed[key] for key in ('version', 'metadata_key', 'metadata_md5', 'last_modified')}
            changed = observed['metadata_md5'] != target['previous_md5']
            counts['changed_md5' if changed else 'same_md5'] += 1
        else:
            counts['unavailable'] += 1
    refresh = work / '_refresh.json'
    original.acquire_pmc.frozen(refresh, dict(selected_versions=versions, recovery_counts=dict(counts), inputs=observations))
    ref = binding(ROOT, refresh)
    final = work / '_manifest.json'
    if versions and not final.is_file():
        original.SIZE = len(versions)
        original.run(work, ref, decisions, 1, work.name)
    summary = dict(at=now(), sources=batches, requested=len(targets), header_verdicts=dict(counts),
                  inputs=[binding(ROOT, frozen), ref, *observations],
                  outputs=[binding(ROOT, final)] if final.is_file() else [])
    atomic_json(work / '_recovery-manifest.json', summary)
    print(f'{len(targets)} incomplete objects checked, {len(versions)} current metadata keys validated', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--batch', action='append', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,65}', value) for value in (args.run_id, *args.batch)):
        parser.error('invalid recovery run IDs')
    if len(set(args.batch)) != len(args.batch) or not args.run_id.startswith('agris-pmc-recovery-'):
        parser.error('recovery inputs must be unique and publish to a recovery run')
    work = INTERIM / args.run_id
    with lease(work / '_controller.lock'):
        if not (work / '_recovery-manifest.json').is_file():
            run(work, args.batch)


if __name__ == '__main__':
    main()
