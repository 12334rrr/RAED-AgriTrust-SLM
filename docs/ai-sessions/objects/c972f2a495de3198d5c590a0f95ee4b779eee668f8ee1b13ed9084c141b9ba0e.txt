"""Build a sub-1,000,000,000-byte encrypted seed ZIP, not a full-data backup."""
from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import json
import re
from pathlib import Path
import shutil
import subprocess
import zipfile

_spec = importlib.util.spec_from_file_location('transfer_project', Path(__file__).with_name('transfer_project.py'))
transfer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(transfer)
MAX_ZIP_BYTES = 1_000_000_000
CORE = transfer.STATIC_TOP - {'.git'}
SEED_PREFIXES = (
    'data/fixtures/', 'data/manifests/', 'data/eval/', 'data/raw/discovered/',
    'data/interim/qualification/qualification-20261009-01/rights-research/',
    'data/interim/auto-release/auto-release-20261010-01/rights-audit/',
    'data/raw/external/chinapesticide/', 'data/raw/external/openstd/',
    'data/raw/external/cropdp-kg/', 'data/raw/external/agribench/',
)
SEED_FILES = {
    'data/README.md', 'data/raw/external/mxode-chinese-qa-afaf.parquet',
    'data/interim/official-qa-pool.jsonl', 'data/interim/agris-ods-files.json',
    'data/interim/agris-download-log.jsonl',
}


def selected(path):
    parts = path.split('/')
    if '__pycache__' in parts or path.endswith(('.pyc', '.pyo')):
        return False
    if len(parts) == 1 or parts[0] in CORE:
        return True
    if path in SEED_FILES or any(path.startswith(p) for p in SEED_PREFIXES):
        return True
    if path.startswith('data/raw/') and not path.startswith('data/raw/external/'):
        return True
    return fnmatch.fnmatchcase(path, 'data/interim/crawl-log*.jsonl')


def git(root, *args):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True,
                            env={**__import__('os').environ, 'GIT_OPTIONAL_LOCKS': '0'})
    if result.returncode:
        raise RuntimeError('Local Git history operation failed; credential-bearing output withheld.')
    return result.stdout.strip()


def make_zip(folder, target, max_bytes=MAX_ZIP_BYTES):
    folder, target = Path(folder).resolve(), Path(target).resolve()
    if target.exists() or target.is_relative_to(folder):
        raise ValueError('ZIP must be a new file outside the delivery directory.')
    nodes = list(folder.rglob('*'))
    files = sorted(p for p in nodes if p.is_file())
    if any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)() for p in nodes) or any(p.suffix == '.key' for p in files):
        raise ValueError('Links and transfer keys cannot be inside the ZIP.')
    # ZIP_STORED avoids wasting CPU trying to recompress authenticated ciphertext.
    if sum(p.stat().st_size + len(p.relative_to(folder).as_posix().encode('utf-8')) * 2 + 200
           for p in files) + 1000 >= max_bytes:
        raise ValueError('Delivery exceeds the strict decimal 1 GB budget.')
    partial = target.with_name(target.name + '.partial')
    if partial.exists():
        raise FileExistsError('A previous partial ZIP exists; choose another output.')
    try:
        with zipfile.ZipFile(partial, 'x', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            for p in files:
                archive.write(p, p.relative_to(folder).as_posix())
        if partial.stat().st_size >= max_bytes:
            raise ValueError('ZIP is not below the requested byte limit.')
        with zipfile.ZipFile(partial) as archive:
            if archive.testzip() is not None:
                raise ValueError('ZIP CRC verification failed.')
        partial.replace(target)
    except BaseException:
        if partial.exists() and partial.parent == target.parent:
            partial.unlink()
        raise
    return {'zip_bytes': target.stat().st_size, 'max_zip_bytes': max_bytes,
            'zip_crc_verified': True, 'file_count': len(files)}


def prepare(root, stage, history, run_id, reference_manifest=None):
    root, stage, history = Path(root).resolve(), Path(stage).resolve(), Path(history).resolve()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,80}', run_id):
        raise ValueError('Unsafe reproduction run ID.')
    if not stage.is_relative_to(root / 'data/interim/migration') or stage.exists():
        raise ValueError('Staging must be an unused directory under data/interim/migration.')
    rows, _ = transfer.inventory(root)
    references = {}
    if reference_manifest:
        with Path(reference_manifest).open(encoding='utf-8') as handle:
            references = {row['path']: row for row in map(json.loads, handle)}
    source_head = git(root, 'rev-parse', 'HEAD')
    stage.mkdir(parents=True)
    transfer.owner_only(stage)
    git(root, 'clone', '--quiet', '--no-checkout', str(history), str(stage))
    # A prepared bundle may precede the last small documentation commit.
    git(stage, 'fetch', '--quiet', '--no-tags', str(root), source_head)
    branch = git(root, 'symbolic-ref', '--short', 'HEAD')
    git(stage, 'update-ref', 'refs/heads/' + branch, source_head)
    git(stage, 'symbolic-ref', 'HEAD', 'refs/heads/' + branch)
    git(stage, 'read-tree', 'HEAD')
    # Preserve the source index/staged state while dropping only Git garbage.
    for name in ('config', 'index'):
        source = root / '.git' / name
        if source.is_file():
            shutil.copy2(source, stage / '.git' / name)
    omitted, count, source_bytes = [], 0, 0
    for row in rows:
        rel = row['path']
        if rel.startswith('.git/'):
            continue
        if not selected(rel):
            omitted.append(row)
            continue
        source, target = root / rel, stage / rel
        if not transfer.same_stat(source, row):
            raise ValueError('A seed input changed before freezing.')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        if not transfer.same_stat(source, row) or not transfer.same_stat(target, row):
            raise ValueError('A seed input changed while freezing.')
        count += 1
        source_bytes += row['bytes']
    if git(root, 'rev-parse', 'HEAD') != source_head:
        raise ValueError('Git changed while capturing the compact snapshot.')
    meta = stage / 'outputs/compact-reproduction' / run_id
    meta.mkdir(parents=True)
    extensions = stage / 'data/manifests/dashboard-raw-extensions.json'
    missing_extensions = []
    if extensions.is_file():
        shutil.copy2(extensions, meta / 'original-dashboard-raw-extensions.json')
        extension_data = json.loads(extensions.read_text(encoding='utf-8'))
        present = []
        for entry in extension_data['files']:
            if (stage / entry['path']).is_file():
                present.append(entry)
            else:
                missing_extensions.append(entry)
        extension_data['files'] = present
        extension_data['compact_subset'] = True
        transfer.atomic_json(extensions, extension_data)
        transfer.atomic_json(meta / 'unavailable-dashboard-extensions.json', missing_extensions)
    with (meta / 'omitted-files.jsonl').open('x', encoding='utf-8', newline='\n') as handle:
        for row in omitted:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
    downloads = []
    for row in omitted:
        rel = row['path']
        url = None
        group = None
        if rel.startswith('data/raw/external/agris_ods/') and rel.endswith('.xml'):
            url, group = 'https://agris.fao.org/ods/' + Path(rel).name, 'agris'
        elif rel.startswith('data/raw/external/wikipedia/') and rel.endswith(('.bz2', '.gz')):
            name = Path(rel).name
            date = name.split('-')[1]
            if len(date) == 8 and date.isdigit():
                url, group = 'https://dumps.wikimedia.org/zhwiki/' + date + '/' + name, 'wikipedia'
        if url:
            cached = references.get(rel, {})
            prior_hash = cached.get('sha256') if all(cached.get(k) == row[k] for k in ('bytes', 'mtime_ns')) else None
            downloads.append({'path': rel, 'url': url, 'group': group,
                              'reference_bytes': row['bytes'], 'reference_sha256': prior_hash,
                              'reference_hash_scope': 'previously_verified_snapshot_size_mtime_match' if prior_hash else 'not_available',
                              'identity': 'redownload_may_differ', 'permission_status': 'preserve_source_ledger'})
    transfer.atomic_json(meta / 'download-plan.json', {'version': 1, 'entries': downloads,
                         'network_default': False, 'all_original_data_included': False})
    summary = {'format': 'raed-compact-seed-v1', 'run_id': run_id,
               'source_git_head': source_head, 'original_files': len(rows),
               'original_source_bytes': sum(r['bytes'] for r in rows),
               'seed_source_files': count, 'seed_source_bytes': source_bytes,
               'omitted_files': len(omitted), 'omitted_bytes': sum(r['bytes'] for r in omitted),
               'download_plan_entries': len(downloads), 'complete_data_backup': False,
               'unavailable_dashboard_extensions': len(missing_extensions),
               'recreated_subset_manifests': ['data/manifests/dashboard-raw-extensions.json'],
               'byte_identical_full_reconstruction_promised': False,
               'env_included_exact_bytes': True,
               'user_selected': 'small_package_redownload_recompute_accept_differences'}
    transfer.atomic_json(meta / 'SCOPE.json', summary)
    print(json.dumps(summary), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('prepare')
    for name in ('root', 'stage', 'history'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--reference-manifest', type=Path)
    p = sub.add_parser('zip')
    p.add_argument('--folder', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args.root, args.stage, args.history, args.run_id, args.reference_manifest)
    else:
        print(json.dumps(make_zip(args.folder, args.out)))


if __name__ == '__main__':
    main()
