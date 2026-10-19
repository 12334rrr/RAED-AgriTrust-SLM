"""Resume public-data downloads and create fresh, linked reconstruction configs.

No model API calls, TLS bypasses, source deletion or fabricated old results.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.partial')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def raw_target(root, rel):
    p = PurePosixPath(rel)
    if not rel.startswith('data/raw/') or '\\' in rel or ':' in rel or '..' in p.parts or str(p) != rel:
        raise ValueError('Download destination must be a safe project data/raw path.')
    candidate = root / Path(*p.parts)
    for part in (candidate, *candidate.parents):
        if part == root.parent:
            break
        if part.is_symlink() or getattr(part, 'is_junction', lambda: False)():
            raise ValueError('Download destination cannot traverse links or junctions.')
    target = candidate.resolve()
    if not target.is_relative_to((root / 'data/raw').resolve()):
        raise ValueError('Download destination escapes data/raw.')
    return target


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(4 * 1024 ** 2), b''):
            result.update(chunk)
    return result.hexdigest()


def checked_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443) or p.hostname not in ('agris.fao.org', 'dumps.wikimedia.org') or p.query:
        raise ValueError('Only the public HTTPS AGRIS/Wikimedia plan endpoints are permitted.')
    return url


class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def register_raw(root, rel, group):
    """Append observed new XML to dashboard, without altering old frozen entries."""
    if group != 'agris':
        return
    path = root / 'data/manifests/dashboard-raw-extensions.json'
    payload = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
        'schema_version': 'dashboard-raw-extensions-v1', 'files': []}
    if any(row['path'] == rel for row in payload['files']):
        return
    s = (root / rel).stat()
    payload['files'].append({'role': 'primary', 'dataset': 'AGRIS重新下载[隔离:用途待核验]',
        'path': rel, 'adapter': 'agris', 'bytes': s.st_size, 'mtime_ns': s.st_mtime_ns,
        'parsed_records': None, 'source_id': 'fao-agris-ods-full', 'registered_at': now()})
    payload['generated_at'] = now()
    write_json(path, payload)


def fetch_one(root, row, opener):
    url = checked_url(row['url'])
    target = raw_target(root, row['path'])
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError('Existing raw destination is not a valid nonempty regular file.')
        register_raw(root, row['path'], row['group'])
        return {'path': row['path'], 'status': 'existing', 'bytes': target.stat().st_size,
                'sha256': digest(target), 'fetched_at': None}
    partial = target.with_name(target.name + '.rebuild-download-partial')
    partial_meta = root / 'data/interim/compact-rebuild/_partials' / (hashlib.sha256(row['path'].encode()).hexdigest() + '.json')
    if partial.is_symlink() or partial_meta.is_symlink():
        raise ValueError('Download partial must not be a link.')
    offset = partial.stat().st_size if partial.exists() else 0
    previous = {}
    if partial.exists():
        if not partial_meta.is_file():
            raise ValueError('Unowned partial file; refusing to overwrite it.')
        previous = json.loads(partial_meta.read_text(encoding='utf-8'))
        if previous.get('format') != 'raed-download-partial-v1' or previous.get('url') != url:
            raise ValueError('Partial belongs to a different download.')
    headers = {'User-Agent': 'RAED-AgriTrust-SLM-reproduction/1.0 (private research)',
               'Accept-Encoding': 'identity'}
    validator = previous.get('etag') or previous.get('last_modified')
    if offset and validator:
        headers['Range'] = 'bytes=' + str(offset) + '-'
        headers['If-Range'] = validator
    else:
        offset = 0
    with opener.open(urllib.request.Request(url, headers=headers), timeout=90) as response:
        checked_url(response.geturl())
        resumed = response.status == 206 and offset > 0
        if response.status == 206 and not resumed:
            raise ValueError('Unsolicited partial response cannot initialize a new file.')
        if resumed and not response.headers.get('Content-Range', '').startswith('bytes ' + str(offset) + '-'):
            raise ValueError('Server returned an inconsistent resume range.')
        if resumed and previous.get('etag') and response.headers.get('ETag') != previous['etag']:
            raise ValueError('Remote revision changed; refusing mixed-version file content.')
        if response.status not in (200, 206):
            raise ValueError('Unexpected download HTTP status.')
        if not resumed:
            offset = 0
        content_length = response.headers.get('Content-Length')
        expected = int(content_length) + offset if content_length else None
        maximum = max(int(row.get('reference_bytes', 0)) * 2, 512 * 1024 ** 2)
        if expected and expected > maximum:
            raise ValueError('Remote data exceeds this file download budget.')
        need = (expected or maximum) - offset + 1024 ** 3
        if shutil.disk_usage(target.parent).free < need:
            raise OSError('Download disk needs file space plus a 1 GiB reserve.')
        count, started, progress = offset, time.monotonic(), time.monotonic()
        write_json(partial_meta, {'format': 'raed-download-partial-v1', 'url': url,
                   'etag': response.headers.get('ETag'),
                   'last_modified': response.headers.get('Last-Modified')})
        with partial.open('ab' if resumed else 'wb') as handle:
            while True:
                chunk = response.read(4 * 1024 ** 2)
                if not chunk:
                    break
                count += len(chunk)
                if count > maximum:
                    raise ValueError('Download exceeded the bounded file size.')
                handle.write(chunk)
                if time.monotonic() - progress > 30:
                    print(json.dumps({'phase': 'download', 'bytes': count,
                                      'elapsed_seconds': round(time.monotonic() - started, 1)}), flush=True)
                    progress = time.monotonic()
        if count == 0 or (expected is not None and count != expected):
            raise ValueError('Incomplete HTTP body; partial retained for resumption.')
    reference = row.get('reference_sha256')
    actual = digest(partial)
    partial.replace(target)
    register_raw(root, row['path'], row['group'])
    return {'path': row['path'], 'status': 'downloaded', 'bytes': count, 'sha256': actual,
            'reference_sha256_match': actual == reference if reference else None,
            'reference_bytes_match': count == row.get('reference_bytes'), 'fetched_at': now()}


def fetch(root, plan, allow_network, group, limit=None):
    if not allow_network:
        raise ValueError('Public downloads require the explicit --allow-network option.')
    entries = json.loads(plan.read_text(encoding='utf-8'))['entries']
    entries = [row for row in entries if row['group'] == group]
    if limit is not None:
        if limit < 1:
            raise ValueError('Download limit must be positive.')
        entries = entries[:limit]
    context = ssl.create_default_context()
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context), HTTPSRedirect())
    log = root / 'data/interim/compact-rebuild/_downloads.jsonl'
    log.parent.mkdir(parents=True, exist_ok=True)
    failed, done = 0, 0
    with log.open('a', encoding='utf-8', newline='\n') as handle:
        for row in entries:
            try:
                result = fetch_one(root, row, opener)
                done += 1
            except (ValueError, OSError, urllib.error.URLError, http.client.HTTPException) as exc:
                failed += 1
                result = {'path': row.get('path'), 'status': 'unavailable', 'error_type': type(exc).__name__}
            handle.write(json.dumps(result, ensure_ascii=False) + '\n')
            handle.flush()
            print(json.dumps({'phase': 'download_file', 'finished': done, 'unavailable': failed,
                              'total': len(entries)}), flush=True)
            time.sleep(1)
    return {'finished': done, 'unavailable': failed, 'total': len(entries),
            'complete': failed == 0, 'byte_identical_full_reconstruction': False}


def configs(root, run_id):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,80}', run_id):
        raise ValueError('Unsafe reconstruction run ID.')
    out = root / 'outputs/compact-reproduction' / run_id / 'configs'
    if out.exists():
        raise FileExistsError('Choose a fresh reconstruction run ID; configs are never overwritten.')
    full = json.loads((root / 'configs/data-full-unification.json').read_text(encoding='utf-8'))
    qual = json.loads((root / 'configs/data-qualification.json').read_text(encoding='utf-8'))
    auto = json.loads((root / 'configs/auto-release.json').read_text(encoding='utf-8'))
    base_id, qual_id, release_id = run_id + '-full', run_id + '-qualification', run_id + '-release'
    for obj in (qual, auto):
        obj['baseline_run']['run_id'] = base_id
    research = root / qual['research']['dir']
    new_research = root / 'data/interim/qualification' / qual_id / 'rights-research'
    if new_research.exists():
        raise FileExistsError('New qualification evidence directory already exists.')
    if research.is_dir():
        shutil.copytree(research, new_research)
    qual['research']['dir'] = new_research.relative_to(root).as_posix()
    qual['research']['brief'] = (new_research / 'brief.json').relative_to(root).as_posix()
    auto['prior_qualification_run'] = qual_id
    auto['prior_config'] = (out / 'qualification.json').relative_to(root).as_posix()
    auto['evaluation']['pending_questions_file'] = 'data/quarantine/full-unification/' + base_id + '/r4_candidates.jsonl'
    # Existing audited source permission evidence is preserved. New inputs still
    # pass all source/content gates; no new expert or teacher result is invented.
    for name, obj in [('full.json', full), ('qualification.json', qual), ('release.json', auto)]:
        write_json(out / name, obj)
    result = {'full_run': base_id, 'qualification_run': qual_id, 'release_run': release_id,
              'configs_dir': out.relative_to(root).as_posix(), 'human_review_added': False,
              'network_model_calls_enabled': False, 'byte_identical_reconstruction': False}
    write_json(out / 'RUNS.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('.'))
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('fetch')
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--group', choices=('agris', 'wikipedia'), default='agris')
    p.add_argument('--allow-network', action='store_true')
    p.add_argument('--limit', type=int)
    p = sub.add_parser('configs')
    p.add_argument('--run-id', required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.command == 'fetch':
        result = fetch(root, args.plan.resolve(), args.allow_network, args.group, args.limit)
    else:
        result = configs(root, args.run_id)
    print(json.dumps(result), flush=True)
    if args.command == 'fetch' and not result['complete']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
