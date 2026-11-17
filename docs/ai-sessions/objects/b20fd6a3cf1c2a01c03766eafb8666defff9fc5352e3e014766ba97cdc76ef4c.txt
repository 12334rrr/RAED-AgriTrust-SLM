"""Continue existing evidence jobs with reversible short model-facing IDs."""
import argparse
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.codex_aliases import invoke_resolved
from raed_agritrust.data_completion import binding,dump
import run_codex_data_preparation as producer

original_invoke=producer.invoke

def invoke(out,packet,stage,data,model,proxy):
    return invoke_resolved(original_invoke,ROOT,out,packet,stage,data,model,proxy)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-id',required=True);p.add_argument('--target',type=int,default=20000)
    p.add_argument('--batch-size',type=int,default=24);p.add_argument('--model',default='gpt-6.1-sol')
    p.add_argument('--proxy',default='http://127.0.0.1:7890');a=p.parse_args()
    if not re.fullmatch('[a-z0-9-]{3,90}',a.run_id)or not 1<=a.batch_size<=48:p.error('invalid arguments')
    out=ROOT/'data/processed/codex-preparation'/a.run_id
    dump(out/'pipeline-extension-v2.json',dict(version='short-model-ids-v1',model=a.model,
         inputs=[binding(ROOT,Path(__file__)),binding(ROOT,ROOT/'src/raed_agritrust/codex_aliases.py')],
         scope='reversible aliases; original IDs and frozen old model replies retained'))
    producer.invoke=invoke
    producer.run(a)
