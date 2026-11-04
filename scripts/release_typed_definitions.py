"""Build or independently replay an immutable typed-definition release."""
import argparse
import json
from pathlib import Path
from raed_agritrust.typed_definition_training import build, verify_release


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('.'))
    sub=p.add_subparsers(dest='command',required=True)
    b=sub.add_parser('build');b.add_argument('--config',type=Path,required=True);b.add_argument('--run-id',required=True)
    v=sub.add_parser('verify');v.add_argument('--manifest',type=Path,required=True)
    a=p.parse_args()
    if a.command=='build':print(build(a.root,a.config,a.run_id))
    else:print(json.dumps(verify_release(a.root,a.manifest),ensure_ascii=False,sort_keys=True))


if __name__=='__main__':main()
