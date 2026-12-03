"""Locate AGRIS DOIs entirely locally using official PMC identifier and S3 exports."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from raed_agritrust.acquisition import Queue, SCHEMA, lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

INTERIM = ROOT / 'data/interim'
OUTPUT = ROOT / 'data/processed/r1-agris-pmc-discovery'
ROUTING = ROOT / 'data/processed/r1-agris-doi-routing'
INVENTORY = ROOT / 'data/manifests/global-pmc-inventory-selection-20261024-01/selection.json'
EXISTING = INTERIM / 'data-continuation-20261117-01/_pmc-remaining.json'
MAP_RUN = 'agris-pmc-ids-20261202-01'
MAP_SIZE = 259489872
MAP_URL = 'https://ftp.ncbi.nlm.nih.gov/pub/pmc/PMC-ids.csv.gz'
PMCID = re.compile(r'PMC([0-9]+)\Z')
KEY = re.compile(r'metadata/PMC([0-9]+)\.([0-9]+)\.json\Z')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def acquire_map():
    source = 'pmc-published-id-crossreference'
    raw = ROOT / 'data/raw/external/pmc' / MAP_RUN / 'PMC-ids.csv.gz'
    rights = dict.fromkeys(('index', 'train', 'distill', 'redistribute', 'external_teacher'), 'unknown')
    rights['download'] = 'yes'
    plan = dict(schema_version=SCHEMA, run_id=MAP_RUN, spend_cap=0,
                sources=[dict(source_id=source, official_entry_url='https://pmc.ncbi.nlm.nih.gov/tools/ftp/',
                              status='eligible_for_download', review_method='official_source_checked',
                              human_review_performed=False, expected_objects=1,
                              license_scope='official identifier cross-reference only')],
                objects=[dict(object_id='pmc-ids-20261202', source_id=source, url=MAP_URL,
                              path=raw.relative_to(ROOT).as_posix(), expected_bytes=MAP_SIZE, max_bytes=MAP_SIZE,
                              expected_sha256=None, format='gzip', dataset='PMC官方标识符映射[非知识正文]', rights=rights)],
                allowed_hosts=['ftp.ncbi.nlm.nih.gov'], max_requests=6, max_attempts=4,
                max_transfer_bytes=2 * MAP_SIZE, expanded_max_bytes=2**31, reserve_bytes=80 * 2**30,
                timeout_seconds=60, min_interval_seconds=1)
    work = INTERIM / MAP_RUN
    plan_path = work / '_official-map-plan.json'
    if plan_path.exists() and read(plan_path) != plan:
        raise ValueError('frozen PMC cross-reference plan changed')
    if not plan_path.exists():
        atomic_json(plan_path, plan)
    status_path = work / '_status.json'
    status = read(status_path) if status_path.exists() else {}
    if status.get('status') != 'snapshot_complete':
        status = Queue(ROOT, plan).run()
    if status['status'] != 'snapshot_complete' or len(status['objects']) != 1:
        raise RuntimeError('PMC identifiers download is awaiting the acquisition queue')
    raw_ref = binding(ROOT, raw)
    item = status['objects'][0]
    if (item['state'] != 'downloaded_verified' or item['spec'] != plan['objects'][0]
            or (item['sha256'], item['bytes']) != (raw_ref['sha256'], MAP_SIZE)):
        raise ValueError('official identifier export differs from verified acquisition')
    return raw, [raw_ref, binding(ROOT, status_path), binding(ROOT, plan_path)]


def read_matches(path, dois):
    matches = defaultdict(set)
    invalid = set()
    scanned = 0
    with gzip.open(path, 'rt', encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or not {'DOI', 'PMCID'} <= set(reader.fieldnames):
            raise ValueError('official PMC identifier file schema changed')
        for row in reader:
            scanned += 1
            doi = (row['DOI'] or '').strip().casefold()
            if doi not in dois:
                continue
            match = PMCID.fullmatch((row['PMCID'] or '').strip())
            if match:
                matches[doi].add(match[1])
            else:
                invalid.add(doi)
    if not scanned:
        raise ValueError('official PMC identifier export is empty')
    return matches, invalid, scanned


def select_versions(ids, paths):
    versions = {}
    for path in paths:
        with gzip.open(path, 'rt', encoding='utf-8', newline='') as stream:
            for row in csv.reader(stream, strict=True):
                if len(row) != 4 or row[0] != 'pmc-oa-opendata' or not (match := KEY.fullmatch(unquote(row[1]))):
                    raise ValueError('official S3 metadata inventory schema changed')
                pid, version = match[1], int(match[2])
                if pid not in ids:
                    continue
                checksum = row[3].strip('"')
                if not re.fullmatch('[0-9a-f]{32}', checksum):
                    raise ValueError('S3 metadata inventory lacks a whole-object checksum')
                selected = dict(version=version, metadata_key=match[0], metadata_md5=checksum, last_modified=row[2])
                previous = versions.get(pid)
                if previous and previous['version'] == version and previous != selected:
                    raise ValueError('S3 inventory disagrees on one metadata version')
                if not previous or version > previous['version']:
                    versions[pid] = selected
    return versions


def publish(out, route):
    path = route / 'manifest.json'
    worklist, = (ref for ref in read(path)['outputs'] if Path(ref['path']).name == 'worklist.txt')
    verify_binding(ROOT, worklist)
    dois = (ROOT / worklist['path']).read_text().splitlines()
    if not dois or len(set(dois)) != len(dois) or not all(re.fullmatch(r'10\.\d{4,9}/\S+', d) for d in dois):
        raise ValueError('invalid frozen AGRIS DOI worklist')
    raw, refs = acquire_map()
    refs.extend([worklist, *(binding(ROOT, p) for p in (path, Path(__file__), INVENTORY, EXISTING))])
    matches, invalid, scanned = read_matches(raw, set(dois))
    ids = Counter(pid for key, values in matches.items() for pid in values)
    existing = set(read(EXISTING)['esearchresult']['idlist'])
    for report in (ROOT / 'data/raw/external/pmc').glob('*/metadata/PMC*.json'):
        if (match := re.fullmatch(r'PMC(\d+)\.\d+\.json', report.name)):
            existing.add(match[1])
    candidates = {next(iter(values)) for doi, values in matches.items()
                  if len(values) == 1 and doi not in invalid and ids[next(iter(values))] == 1} - existing
    inventories = []
    for ref in read(INVENTORY)['inventory_inputs']:
        file = ROOT / ref['path']
        bound = binding(ROOT, file)
        if bound['sha256'] != ref['sha256']:
            raise ValueError('frozen S3 metadata inventory shard changed')
        refs.append(bound)
        inventories.append(file)
    versions = select_versions(candidates, inventories)
    counts = Counter()
    decisions = out / 'doi-decisions.jsonl'
    with decisions.open('w', encoding='utf-8') as stream:
        for doi in dois:
            located = matches.get(doi, set())
            if doi in invalid or len(located) > 1 or any(ids[pid] > 1 for pid in located):
                state = 'ambiguous_identifier'
            elif not located:
                state = 'absent_in_pmc_identifier_snapshot'
            elif (pid := next(iter(located))) in existing:
                state = 'already_archived_or_in_pmc_source_queue'
            elif pid not in versions:
                state = 'requires_newer_s3_inventory_or_version_lookup'
            else:
                state = 'official_version_awaiting_article_permission_check'
            counts[state] += 1
            stream.write(json.dumps(dict(doi=doi, pmcids=sorted('PMC' + pid for pid in located), state=state)) + '\n')
    if sum(counts.values()) != len(dois) or counts['official_version_awaiting_article_permission_check'] != len(versions):
        raise ValueError('PMC discovery decisions do not balance')
    selection = out / 'versions.json'
    atomic_json(selection, dict(selected_versions=versions, provenance='official dated S3 metadata inventory'))
    summary = dict(at=now(), doi_input=len(dois), identifier_records_scanned=scanned, counts=counts,
                   scope='Identifiers and available metadata versions; article permission remains for the next stage.',
                   doi_queries_sent=0, paid_calls=0, formal_R1_qualified=0)
    atomic_json(out / 'report.json', summary)
    for ref in refs:
        verify_binding(ROOT, ref)
    atomic_json(out / 'manifest.json', dict(inputs=refs, outputs=[binding(ROOT, p) for p in
                (decisions, selection, out / 'report.json')]))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--routing', required=True)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[a-z0-9-]{3,90}', value) for value in (args.routing, args.run_id)):
        parser.error('invalid run ID')
    out = OUTPUT / args.run_id
    with lease(out / 'worker.lock'):
        if (out / 'manifest.json').is_file():
            raise FileExistsError('immutable AGRIS PMC discovery publication')
        print(json.dumps(publish(out, ROUTING / args.routing), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
