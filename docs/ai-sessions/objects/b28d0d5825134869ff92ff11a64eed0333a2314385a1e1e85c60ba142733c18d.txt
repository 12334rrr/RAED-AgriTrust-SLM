"""Actually stream every continued-pretraining row into bounded CPU batches."""
import argparse,json,time
from pathlib import Path
from raed_agritrust.paragraph_data import ParagraphData
from raed_agritrust.data_completion import binding

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--manifest',type=Path);p.add_argument('--batch-size',type=int,default=32);p.add_argument('--query');p.add_argument('--preview',action='store_true');a=p.parse_args();v=None
try:
    started=time.perf_counter();root=a.root.resolve();v=ParagraphData(root,binding(root,(root/a.manifest).resolve())if a.manifest else None);count=0;batches=0;first=None;last=0
    for batch in v.batches(a.batch_size):
        count+=len(batch);batches+=1;last=len(batch)
        if first is None:first=batch[0]
    result=dict(status='loaded',knowledge=v.n,actual_training_rows=count,cpu_batches=batches,last_batch_size=last,batch_size=a.batch_size,seconds=round(time.perf_counter()-started,3),model_training_performed=False,view=v.view)
    if a.preview:result['first_actual_sample']=first
    if a.query:result['query_results']=v.page(v.view,a.query)
    print(json.dumps(result,ensure_ascii=False,indent=2))
except(ValueError,OSError,KeyError)as e:p.exit(1,str(e)+'\n')
finally:
    if v is not None:v.close()
