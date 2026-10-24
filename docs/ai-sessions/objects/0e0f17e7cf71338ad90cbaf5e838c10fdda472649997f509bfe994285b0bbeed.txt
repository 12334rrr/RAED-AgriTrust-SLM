"""Freeze a complete eSearch ID set via disjoint publication-year partitions.

Only the declared title-topic query is exhausted, never all agriculture/PMC.
No article body is retrieved by this discovery command.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request
import urllib.error
import shutil
ROOT=Path(__file__).resolve().parents[1]
QUERY='(wheat[Title] OR maize[Title] OR cotton[Title] OR irrigation[Title] OR "plant disease"[Title] OR "soil fertility"[Title]) AND open access[filter]'


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run-id',required=True)
    ap.add_argument('--prior-run',help='reuse exact local cached partition responses without network')
    args=ap.parse_args()
    directory=ROOT/'data/interim'/args.run_id;directory.mkdir(parents=True,exist_ok=True)
    manifest=ROOT/'data/manifests'/args.run_id/'search-partitions.json'
    if manifest.exists():raise FileExistsError('frozen discovery exists')
    if args.prior_run:
        prior=ROOT/'data/interim'/args.prior_run
        for old in prior.glob('_search-*.json'):
            if old.name!='_search-all-selected.json':
                shutil.copy2(old,directory/old.name)
    all_ids=set();partitions=[]
    host_block={'until':0,'forbidden':False}
    def collect(start,end,label):
        local=directory/('_search-'+label+'.json')
        if local.exists():data=json.loads(local.read_text())
        else:
            if host_block['forbidden'] or host_block['until']>time.time():
                partitions.append(dict(label=label,status='blocked_by_access',next_retry_at=host_block['until']))
                return
            url='https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?'+urllib.parse.urlencode(
                dict(db='pmc',term=QUERY+f' AND ("{start}"[Publication Date] : "{end}"[Publication Date])',retmode='json',retmax=10000))
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RAED-AgriTrust-SLM/1.0 public metadata discovery'}),timeout=35) as r:body=r.read(2**20)
                data=json.loads(body);local.write_bytes(body)
            except Exception as exc:
                if isinstance(exc,urllib.error.HTTPError):
                    if exc.code==429:
                        sys_path=str(ROOT/'src')
                        __import__('sys').path.insert(0,sys_path)
                        from raed_agritrust.acquisition import retry_after
                        host_block['until']=retry_after(exc.headers.get('Retry-After'))
                    if exc.code in (401,403):host_block['forbidden']=True
                (directory/'_cooldown.json').write_text(json.dumps(host_block))
                partitions.append(dict(label=label,status='failed',error_type=type(exc).__name__,http_status=getattr(exc,'code',None),next_retry_at=host_block['until']))
                return
            time.sleep(1)
        result=data['esearchresult'];count=int(result['count'])
        if count>10000:
            partitions.append(dict(label=label,status='partial_requires_finer_date_partition',count=count,retmax=len(result['idlist'])))
            return
        if len(result['idlist'])!=count:raise ValueError('eSearch count/returned ID mismatch')
        all_ids.update(result['idlist'])
        partitions.append(dict(label=label,count=count,status='complete',response=str(local.relative_to(ROOT))))
        print(json.dumps(partitions[-1]),flush=True)
    collect('0001/01/01','1999/12/31','before-2000')
    for year in range(2000,2027):collect(f'{year}/01/01',f'{year}/12/31',str(year))
    # Capture explicitly un-dated papers, so date partitions do not hide omissions.
    out=directory/'_search-all-selected.json'
    out.write_text(json.dumps({'esearchresult':{'count':str(len(all_ids)),'idlist':sorted(all_ids,key=int)}},indent=2)+'\n')
    manifest.parent.mkdir(parents=True,exist_ok=True)
    manifest.write_text(json.dumps(dict(query=QUERY,at=datetime.now(timezone.utc).isoformat(),
        scope='publication-date partitions through 2026; undated/future publications not covered',
        status='selected_partitions_complete' if all(p['status']=='complete' for p in partitions) else 'partial',
        selected_unique_ids=len(all_ids),partitions=partitions,ids_path=str(out.relative_to(ROOT))),indent=2)+'\n')

if __name__=='__main__':main()
