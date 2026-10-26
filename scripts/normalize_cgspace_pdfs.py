"""Extract every verified original PDF in a declared completed CGSpace window."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.contract import digest,file_hash
from raed_agritrust.data_pipeline.inventory import atomic_json,now

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--source-run',required=True)
    ap.add_argument('--run-id',required=True);ap.add_argument('--pdf-python',required=True,type=Path)
    ap.add_argument('--plan',type=Path,help='Explicit frozen recovery plan')
    ap.add_argument('--source-status',type=Path,help='Actual recovery queue status; no synthetic queue aliases')
    args=ap.parse_args();directory=ROOT/'data/interim'/args.run_id
    manifest=ROOT/'data/manifests'/args.run_id/'consumption.json'
    if manifest.exists():raise FileExistsError('completed PDF normalization already frozen')
    plan_path=args.plan.resolve() if args.plan else ROOT/'data/interim'/args.source_run/'_configs/assets.json'
    source_status=ROOT/'data/interim'/(args.source_run+'-assets')/'_status.json'
    if args.source_status:source_status=args.source_status.resolve()
    if not plan_path.resolve().is_relative_to(ROOT) or not source_status.resolve().is_relative_to(ROOT):raise ValueError('PDF evidence must stay inside the private workspace')
    plan=json.loads(plan_path.read_text())
    status=json.loads(source_status.read_text());verified={o['id']:o for o in status['objects'] if o['state']=='downloaded_verified'}
    specs=[o for o in plan['objects'] if o['format']=='pdf' and o['object_id'] in verified]
    with lease(directory/'_worker.lock'):
        binding=dict(plan_sha256=digest(plan),pdf_python=str(args.pdf_python.resolve()),
                     source_run=args.source_run,extractor_sha256=file_hash(ROOT/'scripts/extract_pdf_asset.py'),
                     module_sha256=file_hash(ROOT/'src/raed_agritrust/pdf_assets.py'))
        if args.plan or args.source_status:
            binding.update(plan_path=str(plan_path.relative_to(ROOT)),source_status_path=str(source_status.relative_to(ROOT)),source_status_sha256=file_hash(source_status))
        checkpoint=directory/'_checkpoint.json'
        state=json.loads(checkpoint.read_text()) if checkpoint.exists() else dict(binding=binding,completed={},failed={})
        if state['binding']!=binding:raise ValueError('PDF parser/source binding changed; create a fresh run ID')
        for obj in specs:
            key=obj['object_id']
            if key in state['completed'] or key in state['failed']:continue
            source=ROOT/obj['path'];temporary=directory/('_pdf-'+key)
            if temporary.exists():
                raise ValueError('unfinished PDF extraction exists; preserve it and use a fresh run ID')
            sha=verified[key]['sha256']
            if file_hash(source)!=sha:raise ValueError('verified original PDF drift')
            command=[str(args.pdf_python),str(ROOT/'scripts/extract_pdf_asset.py'),'--input',str(source),
                     '--output',str(temporary),'--sha256',sha]
            atomic_json(directory/'_status.json',dict(status='extracting',object_id=key,pid=os.getpid(),command=command,at=now()))
            code=None
            try:
                with (directory/('_'+key+'.log')).open('ab') as log:
                    child=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                    started=time.monotonic();peak_rss=None
                    try:
                        while child.poll() is None:
                            if time.monotonic()-started>120:raise subprocess.TimeoutExpired(command,120)
                            sample=subprocess.run(['ps','-p',str(child.pid),'-o','rss='],capture_output=True,text=True)
                            if sample.returncode==0 and sample.stdout.strip():
                                rss=int(sample.stdout.strip());peak_rss=max(peak_rss or 0,rss)
                                if rss>1536*1024:raise ValueError('isolated PDF observed RSS limit exceeded')
                            time.sleep(.2)
                    except BaseException:
                        child.kill();child.wait();raise
                    code=child.returncode
                if code!=0:raise ValueError('isolated PDF worker exited '+str(code))
                data=json.loads((temporary/'extraction.json').read_text())
                if any(x['pypdf_modules_sha256']!=data['pypdf_modules_sha256'] for x in state['completed'].values()):
                    raise ValueError('pypdf runtime changed during the window')
                data['peak_observed_rss_kib']=peak_rss
                final=ROOT/'data/quarantine/pdf-pages'/args.run_id/key
                final.parent.mkdir(parents=True,exist_ok=True)
                if final.exists():raise FileExistsError('PDF output is immutable')
                os.replace(temporary,final)
                data.update(source_path=obj['path'],item_uuid=obj['item_uuid'],source_metadata_refs=obj['rights_evidence_refs'],
                            output=str(final.relative_to(ROOT)),rights=obj['rights'])
                state['completed'][key]=data
            except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
                state['failed'][key]=dict(error_type=type(exc).__name__,error=str(exc),exit_code=code,at=now())
            atomic_json(checkpoint,state)
        if (args.plan or args.source_status) and file_hash(source_status)!=binding['source_status_sha256']:raise ValueError('recovery queue snapshot changed during PDF extraction')
        report=dict(schema_version='pdf-window-consumption-v1',status='selected_pdfs_parsed_quarantined',at=now(),
            run_id=args.run_id,binding=binding,expected_verified_pdfs=len(specs),parsed_pdfs=len(state['completed']),
            failed_pdfs=len(state['failed']),pages=sum(x['pages'] for x in state['completed'].values()),
            characters=sum(x['characters'] for x in state['completed'].values()),
            exact_fragment_mapping_pages=sum(x['exact_fragment_mapping_pages'] for x in state['completed'].values()),
            records=state['completed'],failures=state['failed'],formal_R1=0,formal_R3=0,formal_R4=0,
            scope='Whole PDF originals retained; page text and operator fragments mapped; table/cell and rendered-layout accuracy not calibrated. No consultation index/training approval.')
        atomic_json(manifest,report);atomic_json(directory/'_status.json',{k:v for k,v in report.items() if k not in ('records','failures')})
        print(json.dumps({k:v for k,v in report.items() if k not in ('records','failures')},indent=2))
