"""Freeze only product links observed in one archived public HSE search page."""
import argparse,json,sys
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from raed_agritrust.hse_register import product_links
from raed_agritrust import hse_register
from raed_agritrust.data_completion import binding,dump,verify_binding


def frozen_display(root,path):
    """Preserve the original raw registration, including its display scope."""
    manifest=root/'data/manifests/dashboard-raw-extensions.json'
    entries=json.loads(manifest.read_text())['files']
    found=[e for e in entries if e['path']==str(path.relative_to(root))]
    if len(found)!=1:raise ValueError('cached raw object lacks unique frozen registration')
    entry=found[0];ref=binding(root,path)
    if any(entry[k]!=ref[k]for k in('bytes','mtime_ns','sha256')):raise ValueError('cached raw object differs from frozen registration')
    if entry['source_id']!='hse-public-pesticide-evidence'or entry['adapter']!='html':raise ValueError('cached HSE registration scope differs')
    return entry,ref


def build(root,search,run_id,output,reuse_plan=None):
    root=Path(root).resolve();search=Path(search).resolve();output=Path(output).resolve()
    if output.exists():raise FileExistsError('frozen plan exists')
    refs=[binding(root,p)for p in (search,Path(__file__),Path(hse_register.__file__))]
    reuse={}
    if reuse_plan:
        reuse_plan=Path(reuse_plan).resolve();refs.append(binding(root,reuse_plan));reuse={s['url']:s for s in json.loads(reuse_plan.read_text())['objects']}
    urls=product_links(search.read_bytes(),'https://secure.pesticides.gov.uk/pestreg/ProdList.asp')
    if not urls or len(urls)>100:raise ValueError('nonempty bounded observed page required')
    raw=root/'data/raw/external/hse/pesticide-evidence-20261104-01'
    for name in ('copyright.html','www.hse.gov.uk-robots.txt','secure.pesticides.gov.uk-robots.txt'):
        refs.append(binding(root,raw/name))
    objects=[]
    for url in urls:
        pid=parse_qs(urlsplit(url).query)['productid'][0];prior=root/'data/raw/external/hse/hse-authorisation-pilot-20261104-01'/('product-'+pid+'.html')
        target=root/reuse[url]['path']if url in reuse else prior if prior.exists()else root/'data/raw/external/hse'/run_id/('product-'+pid+'.html')
        spec=dict(object_id='product-'+pid,source_id='hse-public-pesticide-evidence',url=url,path=str(target.relative_to(root)),format='html',max_bytes=2000000,dashboard_adapter='html',dataset='[评测侧-非知识库] HSE专业用途登记原页 [逐篇范围/安全/时效待审]',rights={k:('yes'if k=='download'else'unknown')for k in('download','index','train','distill','redistribute','external_teacher')},rights_evidence_refs=['https://secure.pesticides.gov.uk/pestreg/ProdSearch.asp','https://www.hse.gov.uk/help/copyright.htm'])
        if target.exists():
            entry,ref=frozen_display(root,target);refs.append(ref);spec['expected_sha256']=ref['sha256'];spec['expected_bytes']=ref['bytes'];spec['dataset']=entry['dataset'];spec['dashboard_adapter']=entry['adapter']
        objects.append(spec)
    plan=dict(schema_version='public-acquisition-queue-v1',run_id=run_id,spend_cap=0,allowed_hosts=['secure.pesticides.gov.uk'],sources=[dict(source_id='hse-public-pesticide-evidence')],objects=objects,max_attempts=2,max_requests=len(objects)*2,max_transfer_bytes=len(objects)*4000000,expanded_max_bytes=4000000,reserve_bytes=50000000000,min_interval_seconds=2,timeout_seconds=25,source_bindings=refs,access_scope='One archived professional-wheat result page only, not the whole register; direct public links, no company/login search. Observed secure-origin robots returned404; public interface explicitly provides access. Download only, no reuse/quality/current-applicability approval.')
    for ref in refs:verify_binding(root,ref)
    output.parent.mkdir(parents=True,exist_ok=True);dump(output,plan);print(json.dumps(dict(objects=len(objects),plan=binding(root,output)),ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default='.');p.add_argument('--search',required=True);p.add_argument('--run-id',required=True);p.add_argument('--output',required=True);p.add_argument('--reuse-plan',help='Reuse already registered raw objects and their immutable display metadata');a=p.parse_args();build(a.root,a.search,a.run_id,a.output,a.reuse_plan)
