"""Read the frozen math inventory separately from historical quality counts."""
import json
from ..data_completion import verify_binding
from ..source_math import VERSION,POINTERS


def current(root):
    ptr=json.loads((root/'data/manifests/active-source-math.json').read_text()); ref=ptr['manifest'];verify_binding(root,ref)
    m=json.loads((root/ref['path']).read_text())
    if m.get('schema_version')!=VERSION:raise ValueError('unsupported math review')
    for name in POINTERS:
        verify_binding(root,next(r for r in m['inputs'] if r['path']=='data/manifests/'+name))
    report_ref=next(r for r in m['outputs'] if r['path'].endswith('/report.json'));verify_binding(root,report_ref)
    return dict(json.loads((root/report_ref['path']).read_text()),status='ready',view_sha256=ref['sha256'])
