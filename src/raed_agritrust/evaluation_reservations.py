"""Conservative union of all frozen R4 candidate families, never a gold grant."""
import json,re
from pathlib import Path
from .data_completion import binding,dump,verify_binding
from .data_pipeline.contract import digest

VERSION='evaluation-family-reservations-v1'


def build(root,manifests,run_id):
    root=Path(root).resolve()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',run_id):raise ValueError('invalid reservation run')
    dest=root/'data/processed/evaluation-reservations'/run_id;dest.mkdir(parents=True,exist_ok=False)
    refs=[];families=set();versions=[]
    pointer=root/'data/manifests/active-evaluation-reservations.json'
    if pointer.exists():
        prior=json.loads(pointer.read_text());old=json.loads((root/prior['manifest']['path']).read_text());verify_binding(root,prior['manifest'])
        for ref in old['inputs']:verify_binding(root,ref)
        if old.get('schema_version')!=VERSION:raise ValueError('invalid prior reservation registry')
        families.update(old['families']);refs.extend(old['inputs']);versions.extend(old['versions'])
    for path in map(Path,manifests):
        path=path.resolve();m=json.loads(path.read_text());items=path.parent/'items.jsonl';refs.extend([binding(root,path),binding(root,items)])
        with items.open()as source:rows=[json.loads(line)for line in source]
        observed={r['source_family']for r in rows}
        if digest(rows)!=m['items_sha256']or observed!=set(m['eval_source_families']):raise ValueError('R4 logical hash or family inventory differs')
        families.update(observed)
        if not any(v['manifest']['path']==str(path.relative_to(root))for v in versions):versions.append(dict(manifest=binding(root,path),items=binding(root,items),query_items=len(rows),source_families=len(observed),formal_R4=0))
    for ref in refs:verify_binding(root,ref)
    dump(dest/'manifest.json',dict(schema_version=VERSION,families=sorted(families),versions=versions,inputs=refs,family_count=len(families),formal_gold_granted=False,scope='Conservative reservation of prior and new held-out candidate families. Quarantining or superseding a QA version never automatically releases its families to training/production. Does not relabel original source splits.'))
    return binding(root,dest/'manifest.json')


def load_active(root):
    root=Path(root).resolve();p=root/'data/manifests/active-evaluation-reservations.json'
    if not p.exists():raise ValueError('active evaluation-family reservation registry required')
    pointer=json.loads(p.read_text());verify_binding(root,pointer['manifest']);m=json.loads((root/pointer['manifest']['path']).read_text())
    if m.get('schema_version')!=VERSION or len(set(m['families']))!=m['family_count']:raise ValueError('invalid family reservation registry')
    for ref in m['inputs']:verify_binding(root,ref)
    return set(m['families']),[binding(root,p),pointer['manifest']]+m['inputs']


def audit_training(root,samples,evidence,output,extra_families=None):
    """Canonical reservations are mandatory; optional exclusions can only add."""
    from .distillation_contract import audit_jsonl
    root=Path(root).resolve();families,refs=load_active(root)
    refs.extend(binding(root,Path(p).resolve())for p in (samples,evidence,Path(__file__)))
    if extra_families is not None:
        extra_families=Path(extra_families).resolve();extra=json.loads(extra_families.read_text())
        if not isinstance(extra,list)or any(not isinstance(x,str)or not x for x in extra):raise ValueError('additional excluded families must be a string list')
        families.update(extra);refs.append(binding(root,extra_families))
    counts=audit_jsonl(samples,evidence,output,families)
    for ref in refs:verify_binding(root,ref)
    output=Path(output).resolve()
    dump(output/'reservation-guard.json',dict(schema_version=VERSION,inputs=refs,excluded_family_count=len(families),counts=counts,formal_R3=0,scope='Canonical held-out-family guard plus mechanical training contract; no teacher calls or expert grounding measurement.'))
    return counts
