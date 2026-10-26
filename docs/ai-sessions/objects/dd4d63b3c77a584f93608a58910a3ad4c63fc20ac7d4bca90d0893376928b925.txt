"""Freeze and normalize each completed Wikipedia-language shard set locally.

The downloader runs independently. Each language's XML selection is audited;
unexpanded wikitext is not published as an approved consultation index.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import os
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from raed_agritrust.acquisition import lease
from raed_agritrust.data_pipeline.inventory import atomic_json,now
from raed_agritrust.data_pipeline.contract import file_hash


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--max-hours',type=float,default=8)
    ap.add_argument('--retrieved-at',default='2026-10-24')
    args=ap.parse_args()
    if not 0<args.max_hours<=24:ap.error('time cap must be in (0,24] hours')
    plan=json.loads(args.plan.read_text());directory=ROOT/'data/interim'/args.run_id
    deadline=time.time()+args.max_hours*3600
    status_ref=ROOT/'data/interim'/plan['run_id']/'_status.json'
    with lease(directory/'_watcher.lock'):
        while time.time()<deadline:
            state=json.loads(status_ref.read_text()) if status_ref.exists() else {'objects':[]}
            verified={r['id'] for r in state['objects'] if r['state']=='downloaded_verified'}
            remaining=[]
            for source in plan['sources']:
                sid=source['source_id'];objects=[o for o in plan['objects'] if o['source_id']==sid]
                language=source['languages'][0]
                run_id='global-wiki-'+language+'-20261024-v2-full'
                if (ROOT/'data/processed/full-unification'/run_id/'COMPLETED').exists():continue
                if not all(o['object_id'] in verified for o in objects):remaining.append(language);continue
                cfg=json.loads((ROOT/'configs/acquisition/20261024/full-article.json').read_text())
                cfg['inputs'].update(selected_paths=[o['path'] for o in objects],provenance_logs=[],html_profiles={},
                    typed_inputs=[dict(path=o['path'],adapter='wikimedia_xml',dataset='Wikipedia-'+language+'-current',
                        source_url='https://'+language+'.wikipedia.org/',revision=o['upstream_release'],original_split='unassigned',language=language) for o in objects])
                rights={p:('yes' if p=='download' else 'unknown') for p in ['download','index','train','distill','redistribute','external_teacher']}
                source_row=dict(source_id=sid,status='rights_review',rights=rights,publisher='Wikimedia contributors',
                    title='Wikipedia current '+language,canonical_url='https://'+language+'.wikipedia.org/',retrieved_at=args.retrieved_at,
                    document_type='other',authority_level='other',contains_personal_data=False,
                    permission_evidence_ref='https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use',
                    reviewer=None,reviewed_at=None,review_due_at=None,retention_rule=None)
                ledger=ROOT/'data/manifests'/run_id/'sources.normalization.json'
                if ledger.exists():
                    if json.loads(ledger.read_text())['records']!=[source_row]:raise ValueError('frozen source ledger differs')
                else:atomic_json(ledger,{'schema_version':'1.0','records':[source_row]})
                cfg['inputs']['source_ledgers']=[ledger.relative_to(ROOT).as_posix()]
                refs=[]
                for marker in sorted((ROOT/'data/processed/full-unification').glob('*/COMPLETED')):
                    old=marker.parent.name
                    if old=='rebuild-20261020-01-full' or old.startswith(('global-wave','global-pmc-','global-wiki-','global-agris-')):
                        path=ROOT/'data/quarantine/full-unification'/old/'state.sqlite'
                        refs.append(dict(path=path.relative_to(ROOT).as_posix(),sha256=file_hash(path)))
                cfg['inputs']['baseline_snapshots']=refs;cfg['execution']['min_free_disk_gib']=80
                config=directory/('_config-'+language+'.json')
                if config.exists():
                    frozen=json.loads(config.read_text())
                    if any(frozen['inputs'][key]!=cfg['inputs'][key] for key in ('selected_paths','typed_inputs','source_ledgers')):
                        raise ValueError('frozen Wikipedia inputs changed; use a new run ID')
                    cfg=frozen  # Keep original completed-baseline bindings on resume.
                else:atomic_json(config,cfg)
                command=[sys.executable,'-u','-m','raed_agritrust.cli','data-unify','--root',str(ROOT),
                    '--config',str(config),'--run-id',run_id]
                if (ROOT/'data/quarantine/full-unification'/run_id/'state.sqlite').exists():command.append('--resume')
                atomic_json(directory/'_status.json',dict(status='normalizing',language=language,at=now(),command=command))
                with (directory/('_normalize-'+language+'.log')).open('ab') as log:
                    proc=subprocess.Popen(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'src')},stdout=log,stderr=subprocess.STDOUT)
                    atomic_json(directory/'_child.json',dict(pid=proc.pid,command=command,at=now()))
                    code=proc.wait()
                with (directory/'_exits.jsonl').open('a') as f:f.write(json.dumps(dict(language=language,pid=proc.pid,exit_code=code,at=now()))+'\n')
                if code:
                    atomic_json(directory/'_status.json',dict(status='normalization_failed',language=language,exit_code=code,at=now()));return
            if not remaining:
                atomic_json(directory/'_status.json',dict(status='declared_language_waves_processed',at=now()));return
            atomic_json(directory/'_status.json',dict(status='waiting_for_verified_shards',languages=remaining,deadline=deadline,at=now()))
            time.sleep(30)
        atomic_json(directory/'_status.json',dict(status='time_cap_checkpoint',at=now()))

if __name__=='__main__':main()
