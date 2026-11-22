"""Replay waves whose previous attempts transferred no PMC metadata."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3

import acquire_pmc

ROOT = acquire_pmc.ROOT
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.acquisition import live_lease
from raed_agritrust.data_completion import binding, verify_binding
from raed_agritrust.data_pipeline.inventory import atomic_json, now

ACQUISITION = 'pmc-data-continuation-20261117-01'
INTERIM = ROOT / 'data/interim'
VERSIONS = INTERIM / 'global-pmc-inventory-selection-20261024-01/_selected-versions.json'


def archive_failed_metadata(prefix, work):
    directory = INTERIM / (prefix + '-metadata')
    archived = work / '_first-metadata-attempt'
    original = INTERIM / prefix
    if not archived.exists():
        report = json.loads((directory / '_status.json').read_text())
        if (live_lease(directory / '_worker.lock') is True
                or report['verified_objects'] or report['transferred_bytes']
                or not report['objects'] or any(row['state'] != 'failed'
                    or 'Connection refused' not in (row['error'] or '') for row in report['objects'])):
            raise ValueError('historical queue is outside the zero-transfer connection failure scope')
        queue = (directory / '_queue.sqlite').as_uri()
        with closing(sqlite3.connect(queue + '?mode=ro', uri=True)) as db:
            attempts, completed_requests = db.execute(
                'SELECT COUNT(*),SUM(http>=100 OR bytes>0) FROM attempt').fetchone()
        if not attempts or completed_requests or attempts != report['requests']:
            raise ValueError('recovery requires logged attempts with no HTTP response')
        # The raw prefix is left untouched. A wholly unsuccessful queue has
        # no usable assets to register or freeze as a downstream product.
        raw = ROOT / 'data/raw/external/pmc' / prefix
        if any(path.is_file() for path in raw.rglob('*')):
            raise ValueError('historical queue already has raw files')
        for name in ('_exit.json', '_article-selection.json'):
            shutil.copyfile(original / name, work / name)
        directory.rename(archived)
    paths = [work / '_exit.json', work / '_article-selection.json',
             archived / '_queue.sqlite', archived / '_status.json']
    prior = work / '_prior-attempt.json'
    if not prior.is_file():
        atomic_json(prior, dict(files=[binding(ROOT, path) for path in paths]))
    for ref in json.loads(prior.read_text())['files']:
        verify_binding(ROOT, ref)
    return binding(ROOT, prior)


def recover(wave, work):
    prefix = ACQUISITION + f'-w{wave:03d}'
    published = ROOT / 'data/manifests' / (prefix + '-index') / 'consumption.json'
    if published.is_file():
        return binding(ROOT, published)
    work.mkdir(parents=True, exist_ok=True)
    prior = archive_failed_metadata(prefix, work)
    source = INTERIM / ACQUISITION
    search = source / f'_search-{wave:03d}.json'
    config = source / f'_configs-{wave:03d}'
    refs = [prior, *[binding(ROOT, path) for path in (
        search, VERSIONS, config / 'pmc-metadata.json', Path(acquire_pmc.__file__), Path(__file__))]]
    plan = work / '_replay-inputs.json'
    if not plan.is_file():
        atomic_json(plan, dict(inputs=refs, wave=wave, prefix=prefix))
    for ref in json.loads(plan.read_text())['inputs']:
        verify_binding(ROOT, ref)
    result = acquire_pmc.run(ROOT, search, prefix, config, VERSIONS)
    atomic_json(work / '_replay-result.json', dict(at=now(), **result))
    if not published.is_file():
        raise RuntimeError(f'no usable original XML recovered for wave {wave:03d}')
    return binding(ROOT, published)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True, choices=('pmc-recover-empty-20261123-01',))
    parser.add_argument('--waves', type=int, nargs='+', required=True)
    args = parser.parse_args()
    if sorted(set(args.waves)) != args.waves or any(not 1 <= wave <= 145 for wave in args.waves):
        parser.error('provide increasing distinct wave numbers')
    work = INTERIM / args.run_id
    with lease(work / '_controller.lock'):
        completed = []
        for wave in args.waves:
            atomic_json(work / '_status.json', dict(at=now(), status='recovering', wave=wave,
                                                  completed=completed))
            completed.append(recover(wave, work / f'_wave-{wave:03d}'))
        atomic_json(work / '_status.json', dict(at=now(), status='verified', completed=completed))
        atomic_json(work / '_manifest.json', dict(inputs=[binding(ROOT, Path(__file__))], outputs=completed))


if __name__ == '__main__':
    main()
