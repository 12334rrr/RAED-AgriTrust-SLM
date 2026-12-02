"""Resume empty canonical PMC waves skipped during a disk-reserve stop."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import time

import acquire_pmc
from recover_empty_pmc_waves import ACQUISITION, INTERIM, ROOT, VERSIONS

from raed_agritrust.acquisition import lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

RUN = 'pmc-recover-disk-gaps-20261202-01'
WAVES = range(17, 42)
DISK_ERROR = 'ResourceLimit: disk reserve boundary'


def read(path):
    return json.loads(path.read_text())


def requeue(plan):
    directory = INTERIM / plan['run_id']
    database = directory / '_queue.sqlite'
    if not database.is_file():
        return 0
    with lease(directory / '_worker.lock'), closing(sqlite3.connect(database)) as db, db:
        count = db.execute("""UPDATE object AS o SET state='queued', next_retry=0, error=NULL,
            attempts=(SELECT COUNT(*) FROM attempt a WHERE a.object_id=o.id AND a.error IS NOT ?)
            WHERE state='blocked_by_resource' AND error=? AND NOT EXISTS (
                SELECT 1 FROM attempt a WHERE a.object_id=o.id AND a.error=?
                AND (a.http IS NOT NULL OR a.bytes<>0))""", (DISK_ERROR, DISK_ERROR, DISK_ERROR)).rowcount
    return count


def wait_for_space(work, wave, floor, completed):
    while (free := shutil.disk_usage(ROOT).free) <= floor:
        atomic_json(work / '_status.json', dict(status='waiting_for_disk', at=now(), wave=wave,
                    completed=completed, free_bytes=free, frozen_reserve_bytes=floor))
        time.sleep(30)


def recover(work, wave, completed):
    base = INTERIM / ACQUISITION
    prefix = f'{ACQUISITION}-w{wave:03d}'
    out = ROOT / 'data/manifests' / (prefix + '-index') / 'consumption.json'
    if out.is_file():
        return binding(ROOT, out)
    config = base / f'_configs-{wave:03d}'
    search = base / f'_search-{wave:03d}.json'
    marker = work / f'_prior-{wave:03d}.json'
    metadata_plan = config / 'pmc-metadata.json'
    if not marker.is_file():
        metadata = read(metadata_plan)
        raw_status = (INTERIM / metadata['run_id'] / '_status.json').read_bytes()
        old = json.loads(raw_status)
        if (old['verified_objects'] or old['transferred_bytes'] or not old['objects']
                or any(row['state'] != 'blocked_by_resource' or row['error'] != DISK_ERROR
                       for row in old['objects'])):
            raise ValueError('historical wave is not a zero-transfer disk gap')
        snapshot = work / f'_prior-object-status-{wave:03d}.json'
        snapshot.write_bytes(raw_status)
        refs = [binding(ROOT, path) for path in (
            snapshot, search, VERSIONS, metadata_plan, INTERIM / prefix / '_exit.json',
            Path(acquire_pmc.__file__))]
        atomic_json(marker, dict(wave=wave, inputs=refs))
    for ref in read(marker)['inputs']:
        verify_binding(ROOT, ref)
    floor = read(metadata_plan)['reserve_bytes']
    while not out.is_file():
        wait_for_space(work, wave, floor, completed)
        # Preserve the metadata membership of a fulltext plan that already froze.
        selected = config / 'pmc-fulltext.json'
        active = read(selected if selected.exists() else metadata_plan)
        resumed = requeue(active)
        atomic_json(work / '_status.json', dict(status='recovering', at=now(), wave=wave,
                    completed=completed, requeued_resource_blocks=resumed))
        result = acquire_pmc.run(ROOT, search, prefix, config, VERSIONS)
        atomic_json(work / f'_result-{wave:03d}.json', dict(at=now(), **result))
        if not out.is_file() and shutil.disk_usage(ROOT).free > floor:
            raise RuntimeError(f'wave {wave} needs source recovery after the acquisition attempt')
    return binding(ROOT, out)


def main():
    work = INTERIM / RUN
    work.mkdir(parents=True, exist_ok=True)
    # The frozen launcher observes this same lease and keeps earlier waves
    # available for the existing sequential licence/screen workers.
    with lease(INTERIM / ACQUISITION / '_controller.lock'):
        completed = []
        for wave in WAVES:
            completed.append(recover(work, wave, completed))
        atomic_json(work / '_status.json', dict(status='verified', at=now(), completed=completed))
        atomic_json(work / '_manifest.json', dict(inputs=[binding(ROOT, Path(__file__))], outputs=completed))


if __name__ == '__main__':
    main()
