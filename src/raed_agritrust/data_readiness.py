"""One current data-readiness receipt; never grants unimplemented R2–R4 acceptance."""
import json
from pathlib import Path
import re

from .data_completion import binding, dump, verify_binding
from .knowledge_quality import verify_qualification
from .reference_safety import check as check_reference
from .dashboard.evaluation_candidates import current as annotation_status

VERSION = 'current-data-readiness-v1'


def inspect(root, r1_manifest, reference_manifest):
    root = Path(root).resolve()
    r1 = verify_qualification(root, r1_manifest)
    reading = check_reference(root, reference_manifest)
    annotations = annotation_status(root)
    if annotations.get('status') != 'ready':
        raise ValueError('current annotation evidence is unavailable')
    # This entry deliberately consumes only the current candidate contracts.
    # A future formal protocol must implement and replay actual metrics,
    # source qualification and expert adjudication, not flip these booleans.
    return dict(schema_version=VERSION, integrity='passed', status='in_progress',
                formal_data_completion=False,
                usable_reference=dict(records=reading['records'], purpose=reading['purpose']),
                R1=r1,
                R2=dict(status='not_measured', **annotations['R2'], target_hit_at_5=.85),
                R3=dict(status='blocked_by_rights', formal_samples=0, sample_target=20000,
                        grounding_rate=None, confidence_interval=None, grounding_target=.9,
                        generation_dataset=None,
                        missing=['qualified train/distill/egress source release and approved teacher execution',
                                 'real generation receipts, semantic three-filter evidence and independent dual review']),
                R4=dict(status='pending_expert_review', **annotations['R4'],
                        target=500, pesticide_target=100, dimension_target=4),
                engineering_remaining=[
                    'R1 substantive quality evidence/calibration and semantic duplicate recall; qualify sufficient real IDs',
                    'R2 qualified evaluation-source adapter, expert qrels export and measured Hit@5/CI',
                    'R3 formal generation/filter/review acceptance adapter beyond the mechanical contract',
                    'R4 qualified reviewed-item/source/safety-coverage acceptance adapter'],
                limitation='Current frozen readiness only. R1 actual subset verifier is implemented; '
                           'R2/R4 are candidate audit contracts and R3 has no formal generation dataset. '
                           'This command cannot grant full R1–R4 acceptance, even if editable counters change.')


def create(root, run_id):
    root = Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}', run_id):
        raise ValueError('invalid readiness run')
    dest = root/'data/processed/data-readiness'/run_id
    dest.mkdir(parents=True, exist_ok=False)
    refs = [binding(root, Path(__file__))]
    pointers = {}
    for name in ('active-knowledge-quality.json', 'active-reference-library.json',
                 'active-retrieval-annotation.json', 'active-r4-candidates.json',
                 'active-evaluation-reservations.json'):
        path = root/'data/manifests'/name
        refs.append(binding(root, path));pointers[name] = json.loads(path.read_text())
    # Freeze every immediate annotation/audit/review manifest and its declared
    # bindings, including empty real-review imports. Payloads stay local.
    for ptr in pointers.values():
        for ref in ptr.values():
            if not isinstance(ref, dict) or not all(k in ref for k in ('path','sha256','bytes','mtime_ns')):
                continue
            verify_binding(root, ref);refs.append(ref)
            if ref['path'].endswith('.json'):
                m = json.loads((root/ref['path']).read_text())
                refs.extend(m.get('inputs', []));refs.extend(m.get('outputs', []))
                for key in ('report','results','items_file','review_packet','source_bindings'):
                    if isinstance(m.get(key), dict):refs.append(m[key])
    r1ref = pointers['active-knowledge-quality.json']['manifest']
    readingref = pointers['active-reference-library.json']['manifest']
    report = inspect(root, root/r1ref['path'], root/readingref['path'])
    refs = list({r['path']: r for r in refs}.values())
    for ref in refs:verify_binding(root, ref)
    dump(dest/'report.json', report)
    dump(dest/'manifest.json', dict(schema_version=VERSION, inputs=refs,
                                   r1_manifest=r1ref, reference_manifest=readingref,
                                   report=binding(root, dest/'report.json')))
    return dest/'manifest.json'


def verify(root, path):
    root = Path(root).resolve();m = json.loads(Path(path).read_text())
    if m.get('schema_version') != VERSION:raise ValueError('unknown readiness protocol')
    for ref in m['inputs'] + [m['report']]:verify_binding(root, ref)
    actual = inspect(root, root/m['r1_manifest']['path'], root/m['reference_manifest']['path'])
    if actual != json.loads((root/m['report']['path']).read_text()):
        raise ValueError('readiness report differs from actual evidence')
    return actual
