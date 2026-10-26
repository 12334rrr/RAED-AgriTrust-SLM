"""Isolated optional pypdf worker. Run with the explicitly pinned PDF runtime."""
import argparse
import json
from pathlib import Path
import resource
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.pdf_assets import extract
from raed_agritrust.data_pipeline.inventory import atomic_json

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--sha256',required=True)
    ap.add_argument('--version',default='6.10.0');args=ap.parse_args()
    # The parent enforces wall time; bounded streams/text/pages remain required
    # even where OS RLIMIT_DATA is advisory. This is not a container sandbox.
    old_soft,old_hard=resource.getrlimit(resource.RLIMIT_DATA)
    limits=dict(inherited_soft=old_soft,inherited_hard=old_hard,requested_soft=1536*2**20)
    try:
        resource.setrlimit(resource.RLIMIT_DATA,(min(1536*2**20,old_hard) if old_hard>=0 else 1536*2**20,old_hard))
        limits['setrlimit_status']='applied'
    except (ValueError,OSError) as exc:
        limits.update(setrlimit_status='unsupported_in_this_runtime',reason=str(exc))
    result=extract(args.input,args.output,expected_sha256=args.sha256,required_version=args.version)
    result['os_resource_limits']=limits
    atomic_json(args.output/'extraction.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
