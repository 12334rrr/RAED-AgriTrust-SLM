"""Inspect a frozen language-review sidecar without changing corpus labels."""
import argparse,json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_pipeline.contract import file_hash
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--release',required=True,type=Path);p.add_argument('--chunk-id',required=True)
    a=p.parse_args();root=Path(a.root).resolve();manifest=json.loads((a.release/'manifest.json').read_text())
    ref=next(r for r in manifest['outputs'] if r['path'].endswith('field-language-review.jsonl'))
    path=(root/ref['path']).resolve()
    if not path.is_relative_to(root) or file_hash(path)!=ref['sha256']:p.error('review sidecar changed')
    found=None
    for line in path.open():
        row=json.loads(line)
        if row['chunk_id']==a.chunk_id:found=row;break
    if found is None:p.error('chunk absent from reviewed issue population')
    print(json.dumps(dict(scope='source-scoped language review; not expert gold or R1 acceptance',result=found),ensure_ascii=False,indent=2))
