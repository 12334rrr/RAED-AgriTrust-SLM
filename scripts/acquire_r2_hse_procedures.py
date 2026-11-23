"""Acquire official HSE evidence and licence terms from a pinned source list."""
import argparse
import json
import subprocess
import sys

from build_r2_hse_procedure_evidence import CONFIG, ORIGIN, ROOT, read
from raed_agritrust.acquisition import Queue, SCHEMA, lease
from raed_agritrust.data_pipeline.contract import digest
from raed_agritrust.data_pipeline.inventory import atomic_json


def build_plan(cfg):
    run = cfg['run']
    source, licence = 'hse-r2-evaluation-procedure', 'r2-ogl-policy-evidence'
    rights = {name: 'yes' if name == 'download' else 'unknown' for name in
              ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')}
    urls = [(key, ORIGIN + path, source) for key, path in cfg['sources'].items()]
    urls.extend([('copyright', cfg['copyright'], source), ('licence', cfg['licence'], licence)])
    objects = [
        dict(object_id=key, source_id=src, url=url,
             path=f'data/raw/external/hse/{run}/{key}.html', format='html', max_bytes=2 * 2**20,
             dashboard_adapter='html', dataset='[评测侧-非知识库] HSE 公共程序与许可证据 [范围待核]',
             rights=rights, rights_evidence_refs=[cfg['copyright'], cfg['licence']])
        for key, url, src in urls
    ]
    return dict(schema_version=SCHEMA, run_id=run, spend_cap=0,
                allowed_hosts=['www.hse.gov.uk', 'www.nationalarchives.gov.uk', 'nationalarchives.gov.uk'],
                sources=[dict(source_id=s) for s in (source, licence)], objects=objects, max_attempts=2,
                max_requests=len(objects) * 2, max_transfer_bytes=len(objects) * 4 * 2**20,
                expanded_max_bytes=2 * 2**20, reserve_bytes=80 * 2**30,
                min_interval_seconds=2, timeout_seconds=25)


def acquire(plan, work):
    path = work / '_plan.json'
    if path.is_file():
        if read(path) != plan:
            raise ValueError('frozen source acquisition plan differs')
    else:
        atomic_json(path, plan)
    state = work / '_status.json'
    existing = read(state) if state.is_file() else {}
    if existing.get('status') == 'snapshot_complete':
        if existing['plan_sha256'] != digest(plan):
            raise ValueError('completed official source receipt differs')
        result = existing
    else:
        result = Queue(ROOT, plan).run()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    plan = build_plan(read(CONFIG))
    work = ROOT / 'data/interim' / plan['run_id']
    with lease(work / '_authority-controller.lock'):
        result = acquire(plan, work)
        print(json.dumps(dict(status=result['status'], verified_objects=result['verified_objects'])), flush=True)
        if args.publish:
            if result['status'] != 'snapshot_complete':
                raise RuntimeError('official source acquisition is incomplete')
            subprocess.run([sys.executable, str(ROOT / 'scripts/build_r2_hse_procedure_evidence.py'),
                            '--run-id', plan['run_id']], cwd=ROOT, check=True)


if __name__ == '__main__':
    main()
