"""Read the current frozen pesticide source packet without granting qualification."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.pesticide_sources import current
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--product-id',default='');p.add_argument('--notice-key',default='');p.add_argument('--page',type=int,default=1);a=p.parse_args();summary=current(a.root);result=current(a.root,a.product_id,a.notice_key,a.page,summary.get('view_sha256',''))if a.product_id or a.notice_key else summary;print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
