"""Build/replay original JATS math inventory and refine the local reading release."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust import source_math,reference_math
from raed_agritrust.data_completion import binding
from raed_agritrust.data_pipeline.inventory import atomic_json

p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
for cmd in ('inventory','verify-inventory','library','verify-library'):
    a=sub.add_parser(cmd); a.add_argument('--root',default='.')
    if cmd in ('inventory','library'): a.add_argument('--run-id',required=True)
    if cmd!='inventory': a.add_argument('--manifest',required=True)
    if cmd in ('verify-inventory','verify-library'): a.add_argument('--activate',action='store_true')
a=p.parse_args(); root=Path(a.root).resolve()
try:
    if a.command=='inventory': result={'manifest':str(source_math.build(root,a.run_id))}
    elif a.command=='library': result={'manifest':str(reference_math.build(root,a.run_id,a.manifest))}
    else:
        module=source_math if a.command=='verify-inventory' else reference_math; result=module.check(root,a.manifest)
        if a.activate:
            name='active-source-math.json' if a.command=='verify-inventory' else 'active-reference-library.json'
            schema='active-source-math-v1' if a.command=='verify-inventory' else 'active-local-reference-library-v1'
            atomic_json(root/'data/manifests'/name,dict(schema_version=schema,manifest=binding(root,Path(a.manifest).resolve())))
    print(json.dumps(result,ensure_ascii=False,indent=2))
except (OSError,ValueError,KeyError,StopIteration) as e: p.exit(1,str(e)+'\n')
