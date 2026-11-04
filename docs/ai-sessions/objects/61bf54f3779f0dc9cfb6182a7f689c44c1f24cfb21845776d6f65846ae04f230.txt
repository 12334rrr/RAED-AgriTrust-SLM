"""Read/search quality-screened candidates; pending is never training acceptance."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.quality_view import QualityView, PURPOSES

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--root', default='.')
p.add_argument('--purpose', choices=PURPOSES, default='index')
p.add_argument('--scope', choices=('machine_screened', 'qualified'), default='machine_screened')
p.add_argument('--query', default='')
p.add_argument('--id')
a = p.parse_args()
v = None
try:
    v = QualityView(a.root, a.purpose, a.scope)
    result = v.detail(a.id, v.view_id) if a.id else dict(summary=v.summary(), page=v.page(v.view_id, a.query))
    print(json.dumps(result, ensure_ascii=False, indent=2))
except (ValueError, OSError, KeyError, StopIteration) as e:
    p.exit(1, str(e)+'\n')
finally:
    if v is not None:
        v.close()
