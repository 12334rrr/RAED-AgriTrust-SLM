"""Resumable official PMC eSearch discovery with date subdivision below 10k."""
from datetime import date,timedelta
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

from .acquisition import retry_after
from .data_pipeline.contract import digest
from .data_pipeline.inventory import atomic_json,now


def split_dates(start,end):
    start,end=date.fromisoformat(start),date.fromisoformat(end)
    if start>=end:return None
    middle=start+(end-start)//2
    return ((start.isoformat(),middle.isoformat()),((middle+timedelta(days=1)).isoformat(),end.isoformat()))


class Discovery:
    def __init__(self,directory,config,fetch=None):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True)
        self.config=config;self.fetch=fetch or self.http
        checkpoint=self.directory/'_checkpoint.json'
        self.state=json.loads(checkpoint.read_text()) if checkpoint.exists() else dict(config_sha256=digest(config),requests=0,cooldown_until=0,access_blocked=False,errors={})
        if self.state['config_sha256']!=digest(config):raise ValueError('discovery configuration changed')
        self.partitions=[];self.ids=set();self.new_requests=0

    def save(self):atomic_json(self.directory/'_checkpoint.json',self.state)

    def http(self,term):
        url='https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?'+urllib.parse.urlencode(dict(db='pmc',term=term,retmode='json',retmax=10000))
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RAED-AgriTrust-SLM/1.0 public agricultural metadata discovery'}),timeout=35) as response:
            body=response.read(2**20+1)
            if len(body)>2**20:raise ValueError('eSearch response budget exceeded')
        time.sleep(1)
        return body

    def collect(self,start,end):
        term=self.config['query']+f' AND ("{start.replace("-","/")}"[Publication Date] : "{end.replace("-","/")}"[Publication Date])'
        key=hashlib.sha256(term.encode()).hexdigest()
        path=self.directory/('_search-'+key+'.json')
        base=dict(start=start,end=end,response=path.name)
        if path.exists():body=path.read_bytes()
        else:
            if (self.state['access_blocked'] or self.state['cooldown_until']>time.time()
                    or self.new_requests>=self.config['max_requests_per_run'] or self.state['errors'].get(key,0)>=3):
                self.partitions.append(dict(**base,status='deferred_access_cooldown_or_budget'));return
            self.new_requests+=1;self.state['requests']+=1;self.save()
            try:
                body=self.fetch(term)
                payload=json.loads(body)
                if 'esearchresult' not in payload or payload['esearchresult'].get('errorlist'):
                    raise ValueError('eSearch returned error or unresolved query term')
                path.write_bytes(body)
            except Exception as exc:
                self.state['errors'][key]=self.state['errors'].get(key,0)+1
                if isinstance(exc,urllib.error.HTTPError):
                    if exc.code in (429,503):self.state['cooldown_until']=retry_after(exc.headers.get('Retry-After'))
                    if exc.code in (401,403):self.state['access_blocked']=True
                self.save();self.partitions.append(dict(**base,status='request_failed',error_type=type(exc).__name__,http_status=getattr(exc,'code',None)));return
        result=json.loads(body)['esearchresult'];count=int(result['count'])
        if count>10000:
            halves=split_dates(start,end)
            if halves is None:
                self.partitions.append(dict(**base,status='single_day_exceeds_10000_requires_secondary_partition',count=count));return
            for a,b in halves:self.collect(a,b)
            return
        ids=result['idlist']
        if len(ids)!=count or len(ids)!=len(set(ids)) or not all(str(x).isdigit() for x in ids):
            raise ValueError('eSearch returned incomplete or malformed leaf IDs')
        self.ids.update(ids)
        entry=dict(**base,status='complete',count=count,response_sha256=hashlib.sha256(body).hexdigest())
        self.partitions.append(entry)
        print(json.dumps(entry),flush=True)

    def run(self):
        for bounds in self.config['date_partitions']:self.collect(*bounds)
        self.save()
        return dict(schema_version='pmc-broad-discovery-v1',at=now(),query=self.config['query'],
                    scope=self.config['scope'],status='selected_partitions_complete' if all(p['status']=='complete' for p in self.partitions) else 'partial',
                    selected_unique_ids=len(self.ids),network_requests_total=self.state['requests'],
                    partitions=self.partitions,config_sha256=digest(self.config))
