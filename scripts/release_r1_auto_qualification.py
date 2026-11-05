"""Build, verify, activate and actually consume the task-spec R1 qualification.

Every decision is replayed from frozen originals. `batches` streams the complete
qualified-ID export in bounded CPU batches; `export` copies bytes and rechecks
SHA-256. No command grants formal R1 acceptance or edits the strict readiness gate.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from raed_agritrust import r1_auto_qualification as q
from raed_agritrust.r1_active_guard import checked_ref, open_qualification
from raed_agritrust.data_pipeline.contract import file_hash

COMMANDS = ('build', 'verify', 'active', 'summary', 'query', 'detail',
            'export', 'reports', 'batches')
p = argparse.ArgumentParser(description=__doc__)
sub = p.add_subparsers(dest='command', required=True)
for name in COMMANDS:
    a = sub.add_parser(name)
    a.add_argument('--root', default='.')
    if name == 'build':
        a.add_argument('--config', required=True)
        a.add_argument('--run-id', required=True)
        a.add_argument('--limit', type=int, default=0,
                       help='diagnostic partial scan; never activatable')
    elif name == 'verify':
        a.add_argument('--manifest', required=True)
        a.add_argument('--activate', action='store_true')
    elif name == 'query':
        a.add_argument('--state', default='')
        a.add_argument('--cid', default='')
        a.add_argument('--limit', type=int, default=10)
        a.add_argument('--after', type=int, default=0)
    elif name == 'detail':
        a.add_argument('--cid', required=True)
    elif name == 'reports':
        a.add_argument('--name', default='')
    elif name == 'export':
        a.add_argument('--role', default='qualified_ids')
        a.add_argument('--out')
    elif name == 'batches':
        a.add_argument('--batch-size', type=int, default=64)
a = p.parse_args()

try:
    if a.command == 'build':
        result = dict(manifest=str(q.build(a.root, a.config, a.run_id, a.limit)))
    elif a.command == 'verify':
        result = q.activate(a.root, a.manifest) if a.activate else q.verify(a.root, a.manifest)
    elif a.command == 'active':
        result = dict(active_manifest=checked_ref(a.root)['path'])
    else:
        v = open_qualification(a.root)
        try:
            if a.command == 'summary':
                result = v.summary()
            elif a.command == 'reports':
                if a.name:
                    if a.name not in q.REPORTS:
                        raise ValueError('unknown qualification report')
                    result = dict(view=v.view, name=a.name,
                                  content=json.loads((v.base / a.name).read_text(encoding='utf-8')))
                else:
                    result = dict(view=v.view, reports=[dict(name=r, bytes=(v.base / r).stat().st_size)
                                                        for r in q.REPORTS])
            elif a.command == 'query':
                result = v.query(a.state, a.cid, a.limit, a.after)
            elif a.command == 'detail':
                result = v.detail(a.cid)
            elif a.command == 'export':
                src = v.export(a.role)
                expected = v.outputs[str(src.relative_to(v.root))]['sha256']
                result = dict(role=a.role, path=str(src), bytes=src.stat().st_size,
                              sha256=file_hash(src), verified=file_hash(src) == expected)
                if a.out:
                    dst = Path(a.out).resolve()
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    h = hashlib.sha256(); size = 0
                    with src.open('rb') as r, dst.open('wb') as w:
                        while block := r.read(1024 * 1024):
                            w.write(block); h.update(block); size += len(block)
                    result.update(download=str(dst), downloaded_bytes=size,
                                  downloaded_sha256=h.hexdigest(),
                                  download_verified=(size == src.stat().st_size and h.hexdigest() == expected))
            else:
                started = time.perf_counter(); rows = batches = last = 0
                for batch in v.batches(a.batch_size):
                    rows += len(batch); batches += 1; last = len(batch)
                result = dict(population=v.n, qualified_ids=v.report['qualified_by_task_spec'],
                              actual_rows=rows, cpu_batches=batches, last_batch_size=last,
                              seconds=round(time.perf_counter() - started, 3),
                              model_training_performed=False)
        finally:
            v.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
except (ValueError, OSError, KeyError, StopIteration, json.JSONDecodeError) as exc:
    p.exit(1, 'R1 qualification error: ' + str(exc) + '\n')
