"""Freeze and normalize the entire verified part of one AGRIS acquisition run.

No linked publication full text is followed. The old v1 permission state stays
unchanged; versioned metadata-scope review and a v2 release are separate work.
"""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from datetime import date
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.contract import file_hash,digest
from raed_agritrust.data_pipeline.inventory import atomic_json,now

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--plan',required=True,type=Path)
    ap.add_argument('--header-audit',required=True,type=Path);ap.add_argument('--run-id',required=True)
    ap.add_argument('--source-id',default='fao-agris-ods-20261025')
    ap.add_argument('--retrieved-at',default='2026-10-25')
    ap.add_argument('--wait-for-run',help='Freeze baselines only after this prior run completes')
    ap.add_argument('--wait-hours',type=float,default=24)
    args=ap.parse_args();plan=json.loads(args.plan.read_text());directory=ROOT/'data/interim'/args.run_id
    import re
    if not all(re.fullmatch('[a-z0-9][a-z0-9-]{2,90}',v) for v in [args.run_id,args.source_id]+([args.wait_for_run] if args.wait_for_run else [])):
        ap.error('invalid source/run ID')
    date.fromisoformat(args.retrieved_at)
    if not 0<args.wait_hours<=24:ap.error('wait-hours must be in (0,24]')
    with lease(directory/'_controller.lock'):
        if (ROOT/'data/processed/full-unification'/args.run_id/'COMPLETED').exists():raise FileExistsError('completed normalization is immutable')
        deadline=time.time()+3600*args.wait_hours
        while args.wait_for_run and not (ROOT/'data/processed/full-unification'/args.wait_for_run/'COMPLETED').exists():
            if time.time()>=deadline:raise TimeoutError('prior snapshot has not completed; no baseline redefinition')
            atomic_json(directory/'_status.json',dict(status='waiting_for_prior_frozen_snapshot',prior_run=args.wait_for_run,at=now()))
            time.sleep(30)
        header_rows=json.loads(args.header_audit.read_text());headers={r['path']:r for r in header_rows}
        with sqlite3.connect(ROOT/'data/interim'/plan['run_id']/'_queue.sqlite') as db:
            selected=[(json.loads(spec),sha) for spec,sha in db.execute("SELECT spec,sha256 FROM object WHERE state='downloaded_verified' ORDER BY id")]
            selected=[(spec,sha) for spec,sha in selected if spec.get('normalization_role','primary')=='primary']
            source_states=dict(db.execute('SELECT state,COUNT(*) FROM object GROUP BY state'))
        if not selected:raise ValueError('no verified AGRIS source files')
        for spec,sha in selected:
            if headers.get(spec['path'],{}).get('sha256')!=sha:raise ValueError('header audit and frozen acquisition differ')
        cfg=json.loads((ROOT/'configs/acquisition/20261024/full-article.json').read_text())
        cfg['inputs'].update(selected_paths=[spec['path'] for spec,_ in selected],typed_inputs=[],provenance_logs=[],html_profiles={})
        rights={p:('yes' if p=='download' else 'unknown') for p in ['download','index','train','distill','redistribute','external_teacher']}
        source=dict(source_id=args.source_id,status='rights_review',rights=rights,publisher='FAO AGRIS',
            title='FAO AGRIS ODS licensed bibliographic metadata snapshot',canonical_url='https://agris.fao.org/agris_ods/',
            retrieved_at=args.retrieved_at,document_type='other',authority_level='other',contains_personal_data=False,
            permission_evidence_ref=str(args.header_audit.relative_to(ROOT)) if args.header_audit.is_absolute() else str(args.header_audit),
            reviewer=None,reviewed_at=None,review_due_at=None,retention_rule=None)
        ledger=ROOT/'data/manifests'/args.run_id/'sources.normalization.json'
        if ledger.exists():
            if json.loads(ledger.read_text())['records']!=[source]:raise ValueError('frozen source declaration differs; use a fresh run ID')
        else:atomic_json(ledger,dict(schema_version='1.0',records=[source]))
        cfg['inputs']['source_ledgers']=[str(ledger.relative_to(ROOT))]
        # Preserve exact old work/split constraints before deriving any new chunks.
        config=directory/'_unification.json'
        if config.exists():
            frozen=json.loads(config.read_text())
            if (frozen['inputs']['selected_paths']!=cfg['inputs']['selected_paths']
                    or frozen['inputs']['source_ledgers']!=cfg['inputs']['source_ledgers']):
                raise ValueError('frozen AGRIS inputs differ; use a fresh run ID')
            cfg=frozen  # New completed baselines cannot silently change this run's split binding.
        else:
            baselines=[]
            for marker in sorted((ROOT/'data/processed/full-unification').glob('*/COMPLETED')):
                old=marker.parent.name
                if old=='rebuild-20261020-01-full' or old.startswith(('global-wave','global-pmc-','global-wiki-','global-agris-')):
                    path=ROOT/'data/quarantine/full-unification'/old/'state.sqlite'
                    baselines.append(dict(path=str(path.relative_to(ROOT)),sha256=file_hash(path)))
            cfg['inputs']['baseline_snapshots']=baselines;cfg['execution']['min_free_disk_gib']=100
            atomic_json(config,cfg)
        binding=dict(plan_sha256=digest(plan),header_audit_sha256=file_hash(args.header_audit),verified_input_files=len(selected))
        saved=directory/'_binding.json'
        if saved.exists():
            previous=json.loads(saved.read_text())
            if any(previous.get(k)!=v for k,v in binding.items()):raise ValueError('frozen AGRIS source/header binding differs')
        else:atomic_json(saved,dict(at=now(),**binding,source_states=source_states,scope='Every verified file of this acquisition run; failed hash-mismatch versions are separate and not accepted. Metadata/title/description only; linked full text not fetched.'))
        command=[sys.executable,'-u','-m','raed_agritrust.cli','data-unify','--root',str(ROOT),'--config',str(config),'--run-id',args.run_id]
        if (ROOT/'data/quarantine/full-unification'/args.run_id/'state.sqlite').exists():command.append('--resume')
        with (directory/'_normalize.log').open('ab') as output:
            child=subprocess.Popen(command,cwd=ROOT,stdout=output,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')})
            atomic_json(directory/'_status.json',dict(status='normalizing',pid=child.pid,command=command,at=now(),input_files=len(selected)))
            code=child.wait()
        atomic_json(directory/'_exit.json',dict(exit_code=code,at=now()))
        raise SystemExit(code)
