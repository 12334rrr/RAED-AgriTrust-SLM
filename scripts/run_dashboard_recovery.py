#!/usr/bin/env python3
"""Run the frozen historical restore from the loopback download manager."""
from __future__ import annotations

import argparse
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from threading import Event, Thread

from freeze_raw_inventory import family

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.dashboard.pipeline_download import coverage, frozen_job_path
from raed_agritrust.dashboard.registration import runtime_receipts
from raed_agritrust.data_pipeline.inventory import atomic_json
from raed_agritrust.raw_recovery import frozen_plan, restore, verify_frozen
from raed_agritrust.raw_pmc_replay import PMC_HOST, replay_pmc


def job_progress(root: Path, targets: dict, job_dir: Path, stop: Event) -> None:
    """Sample checked receipts separately from the independent final replay."""
    expected = sum(obj['expected_bytes'] for obj in targets.values())
    receipts = {}
    while not stop.is_set():
        recent, families, bytes_verified = deque(maxlen=25), Counter(), 0
        for entry_path in runtime_receipts(root).glob('*/*.json'):
            try:
                if entry_path not in receipts:
                    receipts[entry_path] = json.loads(entry_path.read_text())
                entry = receipts[entry_path]
                spec = targets.get(entry['path'])
                if not spec or entry['sha256'] != spec['expected_sha256'] or entry['bytes'] != spec['expected_bytes']:
                    continue
                info = (root / entry['path']).stat()
                if (info.st_mtime_ns, info.st_size) != (entry['mtime_ns'], entry['bytes']):
                    continue
            except (OSError, ValueError, KeyError):
                continue
            group = family(entry['path'])
            families[group] += 1
            bytes_verified += entry['bytes']
            recent.append({'relative_path': entry['path'], 'state': 'verified', 'size': entry['bytes'],
                           'sha256': entry['sha256']})
        atomic_json(job_dir / '_status.json', {
            'phase': 'restoring', 'transferred_bytes': bytes_verified, 'expected_bytes': expected,
            'bytes_is_exact': True, 'percent': round(100 * bytes_verified / expected, 1) if expected else None,
            'target_count': len(targets), 'target_verified': sum(families.values()),
            'by_family': dict(families), 'targets': list(reversed(recent)),
        })
        stop.wait(12)


def run(root: Path, selection: dict, job_dir: Path) -> int:
    baseline = coverage(root)
    if selection.get('baseline_sha256') != baseline.get('physical_manifest_sha256'):
        raise ValueError('冻结恢复任务与基线不匹配。')
    plan, hosts = frozen_plan(root)
    if len(plan['objects']) != baseline['cli_frozen_inventory']['configured_files']:
        raise ValueError('冻结恢复清单与已登记总数不符。')
    selected = selection['family']
    if selected:
        plan['objects'] = [obj for obj in plan['objects'] if family(obj['path']) == selected]
        plan['archives'] = [bundle for bundle in plan['archives'] if family(bundle['archive']['path']) == selected]
        hosts = {host: [obj for obj in objects if family(obj['path']) == selected] for host, objects in hosts.items()}
    targets = {obj['path']: obj for obj in plan['objects']}
    if not targets:
        raise ValueError('所选来源没有可执行的冻结恢复方案。')
    missing_recipes = (baseline['families'][selected]['baseline_files'] if selected else baseline['baseline_files']) - len(targets)
    expected = sum(obj['expected_bytes'] for obj in targets.values())
    state = {'phase': 'restoring', 'target_count': len(targets), 'target_verified': 0,
             'transferred_bytes': 0, 'expected_bytes': expected, 'bytes_is_exact': True,
             'percent': 0, 'targets': []}
    atomic_json(job_dir / '_status.json', state)
    print(json.dumps({'phase': 'restoring', 'objects': len(targets), 'bytes': expected}), flush=True)
    stop = Event()
    worker = Thread(target=job_progress, args=(root, targets, job_dir, stop), daemon=True)
    worker.start()
    error = ''
    try:
        pmc = hosts.get(PMC_HOST, [])
        bulk = [obj for obj in pmc if obj['allowed_hosts'] == [PMC_HOST]]
        ordinary = {**hosts, PMC_HOST: [obj for obj in pmc if obj['allowed_hosts'] != [PMC_HOST]]}
        with ThreadPoolExecutor(max_workers=2) as pool:
            other = pool.submit(restore, root, plan, ordinary)
            if bulk:
                replay_pmc(root, plan, bulk)
            other.result()
    except (OSError, ValueError) as exc:
        error = str(exc)
        print(json.dumps({'restore_error': error}, ensure_ascii=False), flush=True)
    finally:
        stop.set()
        worker.join()
    previous = json.loads((job_dir / '_status.json').read_text())
    atomic_json(job_dir / '_status.json', {**previous, 'phase': 'verifying'})
    report = verify_frozen(root, {**plan, 'blocked_count': 0})
    observed = [row for row in report['items'] if row['ok']]
    failures = [row for row in report['items'] if not row['ok']]
    failures.sort(key=lambda row: 'actual_bytes' not in row)
    atomic_json(job_dir / '_verification.json', {**report, 'baseline_missing_recipes': missing_recipes,
                                               'restore_error': error})
    bytes_verified = sum(row['actual_bytes'] for row in observed)
    samples = [*failures[:12], *observed[:max(13, 25-len(failures))]]
    atomic_json(job_dir / '_status.json', {**state, 'phase': 'verified', 'target_verified': report['verified'],
        'target_failed': report['failed'], 'baseline_missing_recipes': missing_recipes,
        'verification_report': str((job_dir / '_verification.json').relative_to(root)),
        'by_family': dict(Counter(family(row['path']) for row in observed)),
        'transferred_bytes': bytes_verified, 'percent': round(100 * bytes_verified / expected, 1),
        'targets': [{'relative_path': row['path'], 'state': 'verified' if row['ok'] else 'unverified',
                     'size': row.get('actual_bytes', 0), 'sha256': row.get('sha256'),
                     'error': ' · '.join(row['errors'])} for row in samples[:25]],
    })
    return 0 if report['ok'] else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--job-id', required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    job_dir = frozen_job_path(root, args.job_id)
    job_dir.mkdir(parents=True, exist_ok=True)
    with lease(job_dir.parent / '_worker.lock'):
        return run(root, json.loads(args.plan.read_text()), job_dir)


if __name__ == '__main__':
    raise SystemExit(main())
