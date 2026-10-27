"""Pinned optional public World Bank document transport.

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


class WorldBankDocumentsCurlQueue(Queue):
    def __init__(self,root,plan):
        if (not plan.get('allowed_hosts') or not set(plan['allowed_hosts']) <= {'documents.worldbank.org','search.worldbank.org','documents1.worldbank.org'}):
            raise ValueError('document transport is limited to declared official World Bank document hosts')
        transport=plan['transport'];self.binary=Path(transport['binary']).resolve()
        if (not self.binary.is_absolute() or file_hash(self.binary)!=transport['binary_sha256']):
            raise ValueError('pinned system curl binary changed')
        version=subprocess.run([str(self.binary),'--disable','--version'],capture_output=True,text=True,check=True)
        if not version.stdout.startswith('curl '+transport['version']+' '):
            raise ValueError('system curl version changed')
        super().__init__(root,plan)

    def download(self,spec,opener,remaining):
        checked_url(spec['url'],self.plan['allowed_hosts'])
        if spec['format'] not in ('json','html','text','pdf'):raise ValueError('unsupported public document format')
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
