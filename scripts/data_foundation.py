"""Build, verify, activate and actually consume the per-purpose data foundation.

Every command reads only frozen, hash-bound releases. `batches` streams the
complete JSONL export into bounded CPU batches; `export` performs a real copy
and re-verifies bytes and SHA-256. No command grants formal R1-R4 acceptance.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from raed_agritrust import data_foundation as foundation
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
    elif name == 'verify':
        a.add_argument('--manifest', required=True)
        a.add_argument('--activate', action='store_true')
    elif name == 'query':
        for flag in ('state', 'family', 'split', 'cid', 'purpose'):
            a.add_argument('--' + flag, default='')
        a.add_argument('--limit', type=int, default=10)
        a.add_argument('--after', type=int, default=0)
    elif name == 'detail':
        a.add_argument('--cid', required=True)
    elif name == 'export':
        a.add_argument('--role', default='members')
        a.add_argument('--out')
    elif name == 'batches':
        a.add_argument('--batch-size', type=int, default=64)
a = p.parse_args()

v = None
try:
    if a.command == 'build':
        result = dict(manifest=str(foundation.build(a.root, a.config, a.run_id)))
    elif a.command == 'verify':
        result = foundation.activate(a.root, a.manifest) if a.activate else foundation.verify(a.root, a.manifest)
    elif a.command == 'active':
        result = dict(active_manifest=foundation.active(a.root))
    else:
        v = foundation.Foundation(a.root)
        if a.command == 'summary':
            result = v.summary()
        elif a.command == 'reports':
            result = dict(view=v.view, reports=[dict(name=r, bytes=(v.base / r).stat().st_size)
                                                for r in foundation.REPORTS])
        elif a.command == 'query':
            result = v.query(a.state, a.family, a.split, a.cid, a.purpose, a.limit, a.after)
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
                h = hashlib.sha256()
                size = 0
                with src.open('rb') as r, dst.open('wb') as w:
                    while block := r.read(1024 * 1024):
                        w.write(block); h.update(block); size += len(block)
                result.update(download=str(dst), downloaded_bytes=size,
                              downloaded_sha256=h.hexdigest(),
                              download_verified=(size == src.stat().st_size and h.hexdigest() == expected))
                if not result['download_verified']:
                    raise ValueError('downloaded copy failed byte/hash verification')
        else:
            started = time.perf_counter()
            count = 0; batches = 0; first = None; last = 0
            for batch in v.batches(a.batch_size):
                count += len(batch); batches += 1; last = len(batch)
                if first is None:
                    first = batch[0]['chunk_id']
            result = dict(status='loaded', population=v.n, actual_rows=count,
                          cpu_batches=batches, last_batch_size=last,
                          batch_size=a.batch_size, first_chunk_id=first,
                          seconds=round(time.perf_counter() - started, 3),
                          model_training_performed=False, view=v.view)
    print(json.dumps(result, ensure_ascii=False, indent=2))
except (ValueError, OSError, KeyError, StopIteration, sqlite3.DatabaseError) as e:
    p.exit(1, str(e) + '\n')
finally:
    if v is not None:
        v.close()
