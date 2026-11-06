"""Build, verify, activate and actually consume the complete expert-review package.

The package is a local-only artifact for a real agricultural expert. No command
invents a review, grants qualification, edits the strict readiness gate, opens
the teacher gate, or sends data off this host.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from raed_agritrust import expert_review_package as p
from raed_agritrust.data_pipeline.contract import file_hash

COMMANDS = ('build', 'verify', 'active', 'summary', 'query', 'detail', 'reports',
            'export', 'batches', 'review-batch', 'import-decisions')
parser = argparse.ArgumentParser(description=__doc__)
sub = parser.add_subparsers(dest='command', required=True)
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
        a.add_argument('--cohort', default='')
        a.add_argument('--r1-state', default='')
        a.add_argument('--language', default='')
        a.add_argument('--limit', type=int, default=10)
        a.add_argument('--after', type=int, default=0)
    elif name == 'detail':
        a.add_argument('--ordinal', type=int, required=True)
    elif name == 'reports':
        a.add_argument('--name', default='')
    elif name == 'export':
        a.add_argument('--role', default='review_items')
        a.add_argument('--out')
    elif name == 'batches':
        a.add_argument('--batch-size', type=int, default=64)
    elif name == 'review-batch':
        a.add_argument('--offset', type=int, default=0)
        a.add_argument('--limit', type=int, default=10000)
        a.add_argument('--out', required=True)
    elif name == 'import-decisions':
        a.add_argument('--input', required=True)
        a.add_argument('--out', required=True)
        a.add_argument('--roster', default='')
a = parser.parse_args()

try:
    if a.command == 'build':
        result = dict(manifest=str(p.build(a.root, a.config, a.run_id, a.limit)))
    elif a.command == 'verify':
        result = (p.activate(a.root, a.manifest) if a.activate
                  else p.verify(a.root, a.manifest))
    elif a.command == 'active':
        result = dict(active_manifest=p.checked_ref(a.root)['path'])
    elif a.command == 'import-decisions':
        out = Path(a.out).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        result = p.import_decisions(a.root, a.input, out, a.roster or None)
    else:
        v = p.Package(a.root)
        try:
            if a.command == 'summary':
                result = v.summary()
            elif a.command == 'reports':
                if a.name:
                    if a.name not in p.REPORTS:
                        raise ValueError('unknown review package report')
                    result = dict(view=v.view, name=a.name,
                                  content=json.loads((v.base / a.name).read_text(encoding='utf-8')))
                else:
                    result = dict(view=v.view,
                                  reports=[dict(name=r, bytes=(v.base / r).stat().st_size)
                                           for r in p.REPORTS])
            elif a.command == 'query':
                result = v.query(a.cohort, a.r1_state, a.language, a.limit, a.after)
            elif a.command == 'detail':
                result = v.detail(a.ordinal)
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
                            w.write(block)
                            h.update(block)
                            size += len(block)
                    result.update(download=str(dst), downloaded_bytes=size,
                                  downloaded_sha256=h.hexdigest(),
                                  download_verified=(size == src.stat().st_size
                                                     and h.hexdigest() == expected))
            elif a.command == 'batches':
                started = time.perf_counter()
                rows = batches = last = 0
                for batch in v.batches(a.batch_size):
                    rows += len(batch)
                    batches += 1
                    last = len(batch)
                result = dict(population=v.n, actual_rows=rows, cpu_batches=batches,
                              last_batch_size=last,
                              seconds=round(time.perf_counter() - started, 3),
                              expert_reviews_imported=0,
                              model_training_performed=False)
            else:
                dst = Path(a.out).resolve()
                dst.parent.mkdir(parents=True, exist_ok=True)
                h = hashlib.sha256()
                count = size = 0
                with dst.open('wb') as w:
                    for item in v.review_batch(a.offset, a.limit):
                        line = (json.dumps(item, ensure_ascii=False,
                                           sort_keys=True) + '\n').encode('utf-8')
                        w.write(line)
                        h.update(line)
                        size += len(line)
                        count += 1
                result = dict(view=v.view, offset=a.offset, limit=a.limit,
                              rows=count, out=str(dst), bytes=size,
                              sha256=h.hexdigest(),
                              expert_review_performed=False,
                              note='Bounded review batch; every expert field is null.')
        finally:
            v.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
except (ValueError, OSError, KeyError, StopIteration, json.JSONDecodeError,
        sqlite3.DatabaseError) as exc:
    parser.exit(1, 'Expert review package error: ' + str(exc) + '\n')
