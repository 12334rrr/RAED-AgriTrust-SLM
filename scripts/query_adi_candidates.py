"""Read a hash-checked ADI extraction candidate for review, never a use dose."""
import argparse,json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_pipeline.contract import file_hash,row_hash
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--release',type=Path,required=True);p.add_argument('--seq',type=int,required=True)
    a=p.parse_args();m=json.loads((a.release/'manifest.json').read_text());rows=a.release/'adi_candidates.jsonl'
    if file_hash(rows)!=m['rows_sha256']:p.error('candidate file changed')
    found=None
    for line in rows.open():
        r=json.loads(line)
        if r['row_sha256']!=row_hash(r):p.error('row changed')
        if r['seq']==a.seq:found=r
    if found is None:p.error('sequence not found')
    print(json.dumps(dict(scope='ADI extraction review; not application dose or PHI',candidate=found),ensure_ascii=False,indent=2))
