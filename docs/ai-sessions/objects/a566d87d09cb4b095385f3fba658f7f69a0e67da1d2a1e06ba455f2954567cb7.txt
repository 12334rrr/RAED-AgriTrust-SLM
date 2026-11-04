"""Load every actual SFT row into CPU batches, or search the released knowledge."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.training_data import TrainingData
from raed_agritrust.data_completion import binding
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',type=Path,help='Explicit retained release, otherwise the active release');p.add_argument('--query',default='');p.add_argument('--batch-size',type=int,default=8);p.add_argument('--preview',action='store_true');a=p.parse_args();v=None
try:
    root=Path(a.root).resolve();ref=binding(root,(root/a.manifest).resolve())if a.manifest is not None else None
    v=TrainingData(root,ref);batches=list(v.batches(a.batch_size));r=dict(status='loaded',knowledge=len(v.knowledge),evidence_qa=len(v.qas),messages_train=len(v.messages),actual_batch_sizes=[len(b)for b in batches],validated_rows=sum(map(len,batches)),model_training_performed=False,view=v.view)
    if a.query:r['query_results']=v.page(v.view,a.query)
    if a.preview:r['first_actual_training_sample']=v.messages[0]
    print(json.dumps(r,ensure_ascii=False,indent=2))
except(ValueError,OSError,KeyError,StopIteration)as e:p.exit(1,str(e)+'\n')
finally:
    if v is not None:v.close()
