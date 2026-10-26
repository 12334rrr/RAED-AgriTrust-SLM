import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.auto_release.legacy_scope import release
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--config',type=Path,required=True);ap.add_argument('--output-id',required=True);a=ap.parse_args();print(json.dumps(release(ROOT,a.config,a.output_id),ensure_ascii=False,indent=2))
