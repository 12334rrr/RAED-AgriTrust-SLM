"""Freeze public notice links discovered in a bound HSE register review bundle."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.data_completion import binding,dump,verify_binding
from raed_agritrust.hse_register import official_link
from build_hse_acquisition_plan import frozen_display


def build(root,manifest,run_id,output,pilot_plan):
    root=Path(root).resolve();manifest=Path(manifest).resolve();output=Path(output).resolve();pilot_plan=Path(pilot_plan).resolve()
    if output.exists():raise FileExistsError('immutable notice plan exists')
    mf=json.loads(manifest.read_text());refs=[binding(root,p)for p in(manifest,pilot_plan,Path(__file__))]
    for ref in mf['inputs']+mf['outputs']:verify_binding(root,ref)
    discovery=root/next(ref['path']for ref in mf['outputs']if ref['path'].endswith('/notice-discovery.jsonl'))
    refs.append(binding(root,discovery));pilot={s['url']:s for s in json.loads(pilot_plan.read_text())['objects']};objects=[]
    with discovery.open()as src:
        for line in src:
            n=json.loads(line);url=official_link(n['url'],n['url'],'notice');prior=pilot.get(url);target=root/prior['path']if prior else root/'data/raw/external/hse'/run_id/('notice-'+n['notice_key']+'.asset')
            spec=dict(object_id='notice-'+n['notice_key'],source_id='hse-public-pesticide-evidence',url=url,path=str(target.relative_to(root)),format='binary',max_bytes=8000000,dashboard_adapter='file_asset',dataset='[评测侧-非知识库] HSE公开授权公告原件 [格式/版次/安全待审]',rights={k:('yes'if k=='download'else'unknown')for k in('download','index','train','distill','redistribute','external_teacher')},rights_evidence_refs=['https://secure.pesticides.gov.uk/approvaldocs/','https://www.hse.gov.uk/help/copyright.htm'])
            if target.exists():
                # Notice assets use file_asset rather than the HTML-only helper.
                registry=json.loads((root/'data/manifests/dashboard-raw-extensions.json').read_text())['files'];entries=[e for e in registry if e['path']==spec['path']]
                if len(entries)!=1:raise ValueError('cached notice registration missing or ambiguous')
                entry=entries[0];ref=binding(root,target)
                if any(entry[k]!=ref[k]for k in('sha256','bytes','mtime_ns'))or entry['source_id']!='hse-public-pesticide-evidence'or entry['adapter']!='file_asset':raise ValueError('cached notice registration drift')
                refs.append(ref);spec.update(expected_sha256=ref['sha256'],expected_bytes=ref['bytes'],dataset=entry['dataset'])
            objects.append(spec)
    for ref in refs:verify_binding(root,ref)
    plan=dict(schema_version='public-acquisition-queue-v1',run_id=run_id,spend_cap=0,allowed_hosts=['secure.pesticides.gov.uk'],sources=[dict(source_id='hse-public-pesticide-evidence')],objects=objects,max_attempts=2,max_requests=len(objects)*2,max_transfer_bytes=len(objects)*16000000,expanded_max_bytes=16000000,reserve_bytes=50000000000,min_interval_seconds=2,timeout_seconds=25,source_bindings=refs,scope='Only public notice links observed in this source bundle. Compound document_id + notice_number identity retained, including shared document IDs. Raw binary acquisition alone does not validate document signature, content, rights, latest use permission or expert gold.')
    output.parent.mkdir(parents=True,exist_ok=True);dump(output,plan);print(json.dumps(dict(notices=len(objects),plan=binding(root,output)),ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--manifest',required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',required=True);p.add_argument('--pilot-plan',required=True);a=p.parse_args();build(a.root,a.manifest,a.run_id,a.output,a.pilot_plan)
