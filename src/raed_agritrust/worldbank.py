"""Public World Bank JSON transport and exact-number statistical projections.

The optional pinned system curl transport retains the existing asset queue's
rights, attempt, backoff, denial, validation and dashboard registration gates.
It is isolated from the running urllib-based source workers.
"""
from email.parser import BytesParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.error

from .acquisition import Queue, ResourceLimit, UA, checked_url, validate_asset
from .dashboard.registration import raw_path
from .data_pipeline.contract import file_hash


class NumberLexeme(str):
    """An original JSON number token, distinguished from an actual JSON string."""


def parse_page(body, expected_page):
    data=json.loads(body,parse_int=NumberLexeme,parse_float=NumberLexeme)
    if (not isinstance(data,list) or len(data)!=2 or not isinstance(data[0],dict)
            or not isinstance(data[1],list)):
        raise ValueError('World Bank response is not a paginated data array')
    meta,rows=data
    page,pages,total,per_page=(int(meta[k]) for k in ('page','pages','total','per_page'))
    if page!=expected_page or not 1<=page<=pages or not 1<=per_page<=10000 or total<0:
        raise ValueError('World Bank pagination is inconsistent')
    expected=min(per_page,max(0,total-(page-1)*per_page))
    if len(rows)!=expected:raise ValueError('World Bank page rows differ from advertised count')
    return dict(meta),rows


def observation(row, *, indicator_id, source_id, geo_metadata, raw_path, raw_sha256, ordinal):
    if row.get('indicator',{}).get('id')!=indicator_id:
        raise ValueError('observation outside selected indicator')
    country=row.get('country');period=row.get('date');geo=row.get('countryiso3code')
    if (not isinstance(country,dict) or not (geo or country.get('id'))
            or not isinstance(period,str) or not period):
        raise ValueError('observation lacks geography/period identity')
    value=row.get('value')
    if value is None:typed=dict(type='null',lexeme=None)
    elif isinstance(value,NumberLexeme):typed=dict(type='json_number',lexeme=str(value))
    else:raise ValueError('statistical value is neither original JSON number nor null')
    # Some real aggregates have no countryiso3code. Preserve the upstream ID
    # in a separate namespace rather than inventing an ISO code or losing rows.
    identity='countryiso3code:'+geo if geo else 'wb-country-id:'+country['id']
    entity=geo_metadata.get(geo)
    if entity is None and not geo:
        matches=[r for r in geo_metadata.values()if r.get('iso2Code')==country.get('id')]
        if len(matches)==1:entity=matches[0]
    kind=('aggregate' if entity.get('region',{}).get('value')=='Aggregates' else 'country_or_economy') if entity else 'unclassified'
    decimal=row.get('decimal')
    if isinstance(decimal,NumberLexeme):decimal=dict(type='json_number',lexeme=str(decimal))
    return dict(schema_version='worldbank-statistical-observation-v2',indicator_id=indicator_id,
                source_id=source_id,geo_entity_id=identity,geo_entity_name=country.get('value'),
                countryiso3code_original=geo,country_id_original=country.get('id'),
                geo_entity_type=kind,period=period,value=typed,unit_original=row.get('unit'),
                obs_status_original=row.get('obs_status'),decimal_original=decimal,
                source_path=raw_path,source_sha256=raw_sha256,source_json_pointer=f'/1/{ordinal}',
                role='statistical_observation_quarantined_not_knowledge',formal_R1=0,
                scope='Exact JSON numeric lexeme/null; no unit inference, derived prescription or knowledge claim. '
                      'All original fields remain in the hash-bound source JSON pointer.')


class WorldBankCurlQueue(Queue):
    def __init__(self,root,plan):
        if plan.get('allowed_hosts')!=['api.worldbank.org']:
            raise ValueError('curl transport is limited to the declared public World Bank API')
        transport=plan['transport']
        if transport.get('kind')=='worldbank-system-curl':
            binary=shutil.which('curl')
            if not binary:
                raise ValueError('此世界银行采集计划需要系统 curl 7.76 或更高版本。')
            self.binary=Path(binary).resolve()
        else:
            self.binary=Path(transport['binary']).resolve()
            if file_hash(self.binary)!=transport['binary_sha256']:
                raise ValueError('pinned system curl binary changed')
        version=subprocess.run([str(self.binary),'--disable','--version'],capture_output=True,text=True,check=True)
        if transport.get('kind')=='worldbank-system-curl':
            match=re.match(r'curl (\d+)\.(\d+)\.(\d+) ',version.stdout)
            if not match or tuple(map(int,match.groups()))<(7,76,0):
                raise ValueError('此世界银行采集计划需要系统 curl 7.76 或更高版本。')
        elif not version.stdout.startswith('curl '+transport['version']+' '):
            raise ValueError('system curl version changed')
        super().__init__(root,plan)

    def download(self,spec,opener,remaining):
        checked_url(spec['url'],['api.worldbank.org'])
        if spec['format']!='json':raise ValueError('World Bank transport only accepts JSON')
        target=raw_path(self.root,spec['path']);target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            sha=validate_asset(target,spec,self.plan['expanded_max_bytes']);self.register(spec)
            return dict(bytes=target.stat().st_size,sha256=sha,http=None,transferred=0)
        maximum=min(spec['max_bytes'],remaining)
        if maximum<=0 or shutil.disk_usage(self.root).free<maximum+self.plan['reserve_bytes']:
            raise ResourceLimit('World Bank transfer/disk budget')
        self.directory.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(prefix='_curl-',suffix='.part',dir=self.directory);os.close(fd)
        partial=Path(name);headers=partial.with_suffix('.headers')
        # --disable is first: no user curlrc. No redirect, cookie jar, netrc,
        # auth, insecure TLS, proxy override, UA rotation or automatic retry.
        command=[str(self.binary),'--disable','--silent','--show-error','--globoff','--proto','=https',
                 '--max-redirs','0','--max-time',str(self.plan['timeout_seconds']),
                 '--max-filesize',str(maximum),'--retry','0','--fail-with-body',
                 '--user-agent',UA,'--header','Accept-Encoding: identity',
                 '--dump-header',str(headers),'--output',str(partial),'--write-out','%{http_code}',spec['url']]
        self.metrics['http']=-1
        try:
            response=subprocess.run(command,capture_output=True,text=True,timeout=self.plan['timeout_seconds']+5)
        except subprocess.TimeoutExpired as exc:
            self.metrics['bytes']=partial.stat().st_size;raise OSError('curl process timeout; partial retained') from exc
        self.metrics['bytes']=partial.stat().st_size
        try:http=int(response.stdout.strip())
        except ValueError:http=0
        if http:self.metrics['http']=http
        blocks=headers.read_bytes().split(b'\r\n\r\n') if headers.exists() else []
        block=next((b for b in reversed(blocks) if b.startswith(b'HTTP/')),b'')
        fields=BytesParser().parsebytes(block.split(b'\r\n',1)[-1])
        if http>=400:
            raise urllib.error.HTTPError(spec['url'],http,'public API HTTP error',fields,None)
        if response.returncode==63 or partial.stat().st_size>maximum:
            raise ResourceLimit('World Bank response exceeds byte budget')
        if response.returncode:
            raise OSError(f'curl transfer failed ({response.returncode}); partial retained')
        if http!=200:raise ValueError('World Bank redirect/partial/unexpected status refused')
        size=partial.stat().st_size
        if not size or (fields.get('Content-Length') and int(fields['Content-Length'])!=size):
            raise ValueError('World Bank response truncated; partial retained')
        sha=validate_asset(partial,spec,self.plan['expanded_max_bytes'])
        os.replace(partial,target);self.register(spec)
        return dict(bytes=size,sha256=sha,http=http,transferred=size)
