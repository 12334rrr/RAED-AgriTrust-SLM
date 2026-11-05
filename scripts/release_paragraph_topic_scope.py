"""Build, fully verify and atomically activate the topic-remediated CPT release."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from raed_agritrust import paragraph_topic_remediation as release

p = argparse.ArgumentParser(description=__doc__)
sub = p.add_subparsers(dest='command', required=True)
for name in ('build', 'verify'):
    a = sub.add_parser(name)
    a.add_argument('--root', default='.')
    if name == 'build':
        a.add_argument('--config', required=True)
        a.add_argument('--run-id', required=True)
    else:
        a.add_argument('--manifest', required=True)
        a.add_argument('--activate', action='store_true')
a = p.parse_args()
try:
    if a.command == 'build':
        result = dict(manifest=str(release.build(a.root, a.config, a.run_id)))
    else:
        result = release.activate(a.root, a.manifest) if a.activate else release.verify_release(a.root, a.manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))
except (ValueError, OSError, KeyError, StopIteration, sqlite3.DatabaseError) as e:
    p.exit(1, str(e) + '\n')
