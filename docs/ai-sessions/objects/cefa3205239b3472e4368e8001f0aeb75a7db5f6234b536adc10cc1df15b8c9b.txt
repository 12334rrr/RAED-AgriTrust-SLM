"""Audit all selected Wiki prose against original archived Heading nodes."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.wiki_section_audit import audit

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.')
    p.add_argument('--source',type=Path,default=Path('data/manifests/active-consolidated-index.json'))
    p.add_argument('--run-id',required=True)
    args=p.parse_args();root=Path(args.root).resolve();pointer=json.loads((root/args.source).read_text())
    print(json.dumps(audit(root,dict(path=pointer['consumption_path'],sha256=pointer['consumption_sha256']),args.run_id),ensure_ascii=False))
