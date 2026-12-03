"""Resume the AGRIS-to-PMC acquisition series after its original 24-item batches."""
from itertools import count
import json
from pathlib import Path
import shutil
import time

import locate_agris_pmc_originals as discovery
import run_agris_pmc_originals as original

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json, now

DISCOVERY = 'agris-pmc-discovery-20261203-01'
SERIES = 'agris-pmc-series-20261203-01'
PILOTS = ('agris-pmc-originals-20261203-p01', 'agris-pmc-originals-20261203-p02')
BATCH_SIZE = 120
DISK_RESERVE = 80 * 2**30
DISK_ERROR = 'ResourceLimit: disk reserve boundary'
ROOT, INTERIM = discovery.ROOT, discovery.INTERIM


def publish_progress(work, status, **details):
    atomic_json(work / '_status.json', dict(at=now(), status=status, **details))


def freeze_series(work):
    manifest = discovery.OUTPUT / DISCOVERY / 'manifest.json'
    inputs = {Path(ref['path']).name: ref for ref in discovery.read(manifest)['outputs']}
    version_ref, decisions = (inputs[name] for name in ('versions.json', 'doi-decisions.jsonl'))
    for ref in (version_ref, decisions):
        verify_binding(ROOT, ref)
    versions = discovery.read(ROOT / version_ref['path'])['selected_versions']
    ordered = sorted(versions, key=lambda pid: (digest(pid), pid))
    refs = [binding(ROOT, Path(__file__)), binding(ROOT, manifest), version_ref, decisions]
    previous = 0
    for name in PILOTS:
        pilot = INTERIM / name / '_manifest.json'
        source = discovery.read(pilot)
        expected = next(ref for ref in source['inputs'] if Path(ref['path']).name == '_members.json')
        verify_binding(ROOT, expected)
        refs.extend([binding(ROOT, pilot), expected])
        members = discovery.read(ROOT / expected['path'])['esearchresult']['idlist']
        if members != ordered[previous:previous + original.SIZE]:
            raise ValueError('existing pilots differ from their frozen prefix')
        previous += len(members)
    remaining = ordered[previous:]
    path = work / '_versions.json'
    original.acquire_pmc.frozen(path, dict(selected_versions={pid: versions[pid] for pid in remaining},
                                          original_discovery=version_ref, excluded_pilot_members=previous))
    filtered = binding(ROOT, path)
    inputs = work / '_inputs.json'
    if inputs.is_file():
        original_launcher = discovery.read(inputs)['inputs'][0]
        if original_launcher['path'] != refs[0]['path']:
            raise ValueError('the frozen series was created by a different launcher')
        refs[0] = original_launcher
    original.acquire_pmc.frozen(inputs, dict(inputs=[*refs, filtered],
                                batch_size=BATCH_SIZE, candidates=len(remaining), pilots=list(PILOTS)))
    return filtered, decisions, len(remaining)


def wave_attempt(base):
    prior = []
    for attempt in count():
        name = base if attempt == 0 else f'{base}-r{attempt:03d}'
        work = INTERIM / name
        if (work / '_manifest.json').is_file():
            return work, prior
        blocked = []
        for phase in ('metadata', 'fulltext'):
            status = INTERIM / f'{name}-{phase}' / '_status.json'
            if status.is_file() and any(item['state'] == 'blocked_by_resource' and item.get('error') == DISK_ERROR
                                        for item in discovery.read(status)['objects']):
                blocked.append(binding(ROOT, status))
        if not blocked:
            return work, prior
        prior.extend(blocked)


def main():
    work = INTERIM / SERIES
    with lease(work / '_controller.lock'):
        if (work / '_manifest.json').is_file():
            return
        versions, decisions, total = freeze_series(work)
        # The existing single-process worker uses a module-level slicing size.
        # The new window contains only the remainder after the immutable pilots.
        original.SIZE = BATCH_SIZE
        completed = []
        for batch, start in enumerate(range(0, total, BATCH_SIZE), start=1):
            wave, prior = wave_attempt(f'{SERIES}-w{batch:03d}')
            final = wave / '_manifest.json'
            if not final.is_file():
                while (free := shutil.disk_usage(ROOT).free) <= DISK_RESERVE:
                    publish_progress(work, 'waiting_for_disk', batch=batch, free_bytes=free,
                                     frozen_reserve_bytes=DISK_RESERVE, completed=completed)
                    time.sleep(30)
                publish_progress(work, 'processing', batch=batch, run_id=wave.name, completed=completed)
                with lease(wave / '_controller.lock'):
                    if not final.is_file():
                        if prior:
                            for ref in prior:
                                verify_binding(ROOT, ref)
                            original.acquire_pmc.frozen(wave / '_prior-disk-attempts.json',
                                                        dict(batch=batch, inputs=[versions, *prior]))
                        original.run(wave, versions, decisions, batch, wave.name)
            report = discovery.read(final)
            for ref in report['inputs'] + report['outputs']:
                verify_binding(ROOT, ref)
            if report['selected'] != min(BATCH_SIZE, total - start):
                raise ValueError('completed AGRIS wave has different planned membership')
            completed.append(binding(ROOT, final))
            publish_progress(work, 'batch_published', batch=batch, completed=completed)
        atomic_json(work / '_manifest.json', dict(at=now(), selected=total,
                    inputs=[binding(ROOT, work / '_inputs.json'), binding(ROOT, Path(__file__))],
                    outputs=completed))


if __name__ == '__main__':
    main()
