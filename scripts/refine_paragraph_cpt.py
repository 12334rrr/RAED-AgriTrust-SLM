"""Refine a primary paragraph release; activate only after real source replay."""
import argparse,json
from pathlib import Path
from raed_agritrust.paragraph_cpt_refinement import build,verify_release
from raed_agritrust.data_completion import binding,dump

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path('.'));sub=p.add_subparsers(dest='action',required=True)
b=sub.add_parser('build');b.add_argument('--source-manifest',type=Path,required=True);b.add_argument('--config',type=Path,required=True);b.add_argument('--run-id',required=True)
v=sub.add_parser('verify');v.add_argument('--manifest',type=Path,required=True);v.add_argument('--activate',action='store_true');a=p.parse_args();root=a.root.resolve()
if a.action=='build':print(build(root,a.source_manifest,a.config,a.run_id))
else:
    result=verify_release(root,a.manifest)
    if a.activate:
        pointer=root/'data/manifests/active-paragraph-cpt.json';temp=pointer.with_suffix('.json.next');dump(temp,dict(schema_version='active-paragraph-cpt-v1',manifest=binding(root,a.manifest.resolve())));temp.replace(pointer)
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))
