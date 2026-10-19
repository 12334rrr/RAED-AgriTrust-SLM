"""Compact archive limits, credential boundaries and fresh reconstruction links."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compact, rebuild = load('build_compact_transfer'), load('rebuild_compact_project')


class Response(io.BytesIO):
    def __init__(self, body, length=None, status=200, extra=None):
        super().__init__(body)
        self.status = status
        self.headers = {'Content-Length': str(len(body) if length is None else length),
                        'ETag': '"fixture-version"', **(extra or {})}

    def geturl(self):
        return 'https://agris.fao.org/ods/AGRIS.ODS.AB0.xml'


class CompactReproductionTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / 'outputs/migration-tests'
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.base = Path(self.temp.name).resolve()

    def tearDown(self):
        self.assertTrue(self.base.is_relative_to((ROOT / 'outputs/migration-tests').resolve()))
        self.temp.cleanup()

    def row(self):
        return {'path': 'data/raw/external/agris_ods/AGRIS.ODS.AB0.xml', 'group': 'agris',
                'url': 'https://agris.fao.org/ods/AGRIS.ODS.AB0.xml', 'reference_bytes': 8}

    def test_selection_preserves_keys_code_and_critical_seed_but_omits_full_state(self):
        for name in ('.env', 'scripts/untracked.py', 'data/manifests/sources.json',
                     'data/raw/discovered/original.html', 'data/raw/external/mxode-chinese-qa-afaf.parquet'):
            self.assertTrue(compact.selected(name))
        for name in ('data/quarantine/full/state.sqlite', 'data/processed/auto-release/old.jsonl',
                     'outputs/migration/old.zip', '.git/objects/x', 'src/__pycache__/x.pyc'):
            self.assertFalse(compact.selected(name))

    def test_zip_crc_and_cap_without_secret_key(self):
        source = self.base / 'delivery'
        source.mkdir()
        (source / 'README.txt').write_bytes(b'fixture delivery')
        result = compact.make_zip(source, self.base / 'seed.zip', max_bytes=4000)
        self.assertTrue(result['zip_crc_verified'])
        with zipfile.ZipFile(self.base / 'seed.zip') as archive:
            self.assertEqual(archive.read('README.txt'), b'fixture delivery')
        with self.assertRaises(ValueError):
            compact.make_zip(source, self.base / 'too-big.zip', max_bytes=100)
        self.assertFalse((self.base / 'too-big.zip').exists())
        (source / 'secret.key').write_bytes(b'fixture')
        with self.assertRaises(ValueError):
            compact.make_zip(source, self.base / 'with-key.zip')

    def test_existing_zip_and_unowned_partial_are_preserved(self):
        source = self.base / 'delivery'
        source.mkdir()
        output = self.base / 'seed.zip'
        partial = self.base / 'seed.zip.partial'
        partial.write_bytes(b'other work')
        with self.assertRaises(FileExistsError):
            compact.make_zip(source, output)
        self.assertEqual(partial.read_bytes(), b'other work')
        output.write_bytes(b'existing output')
        with self.assertRaises(ValueError):
            compact.make_zip(source, output)
        self.assertEqual(output.read_bytes(), b'existing output')

    def test_public_download_url_and_path_boundaries(self):
        for url in ('http://agris.fao.org/x', 'https://user:pass@agris.fao.org/x',
                    'https://agris.fao.org:123/x', 'https://example.invalid/x',
                    'https://agris.fao.org/x?api_key=fixture'):
            with self.assertRaises(ValueError):
                rebuild.checked_url(url)
        for name in ('../outside', 'data/raw/../../outside', 'data/raw/x:stream', 'data/raw/a\\b'):
            with self.assertRaises(ValueError):
                rebuild.raw_target(self.base, name)

    def test_fetch_requires_network_opt_in(self):
        with self.assertRaises(ValueError):
            rebuild.fetch(self.base, self.base / 'unused.json', False, 'agris')

    def test_download_is_hashed_and_immediately_visible_in_dashboard(self):
        opener = Mock()
        opener.open.return_value = Response(b'<fixture/>')
        result = rebuild.fetch_one(self.base, self.row(), opener)
        self.assertEqual(result['sha256'], hashlib.sha256(b'<fixture/>').hexdigest())
        entries = json.loads((self.base / 'data/manifests/dashboard-raw-extensions.json').read_text(encoding='utf-8'))['files']
        self.assertEqual(entries[0]['path'], self.row()['path'])
        self.assertEqual(entries[0]['bytes'], 10)
        self.assertIn('隔离', entries[0]['dataset'])

    def test_short_body_does_not_publish_and_retry_uses_if_range(self):
        opener = Mock()
        opener.open.return_value = Response(b'abc', length=8)
        with self.assertRaises(ValueError):
            rebuild.fetch_one(self.base, self.row(), opener)
        self.assertFalse((self.base / self.row()['path']).exists())
        opener.open.return_value = Response(b'defgh', status=206,
                                            extra={'Content-Range': 'bytes 3-7/8'})
        result = rebuild.fetch_one(self.base, self.row(), opener)
        self.assertEqual(result['bytes'], 8)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_header('If-range'), '"fixture-version"')
        self.assertEqual((self.base / self.row()['path']).read_bytes(), b'abcdefgh')

    def test_fresh_configs_relink_all_stages_without_mutating_old_configs(self):
        target = self.base / 'restored'
        (target / 'configs').mkdir(parents=True)
        for name in ('data-full-unification.json', 'data-qualification.json', 'auto-release.json'):
            shutil.copy2(ROOT / 'configs' / name, target / 'configs' / name)
        original = (target / 'configs/auto-release.json').read_bytes()
        result = rebuild.configs(target, 'rebuild-fixture')
        folder = target / result['configs_dir']
        auto = json.loads((folder / 'release.json').read_text(encoding='utf-8'))
        qual = json.loads((folder / 'qualification.json').read_text(encoding='utf-8'))
        self.assertEqual(auto['baseline_run']['run_id'], result['full_run'])
        self.assertEqual(qual['baseline_run']['run_id'], result['full_run'])
        self.assertEqual(auto['prior_qualification_run'], result['qualification_run'])
        self.assertIn(result['full_run'], auto['evaluation']['pending_questions_file'])
        self.assertFalse(auto['network']['teacher_calls'])
        self.assertEqual((target / 'configs/auto-release.json').read_bytes(), original)
        with self.assertRaises(FileExistsError):
            rebuild.configs(target, 'rebuild-fixture')

    def test_changed_resume_version_cannot_publish_mixed_content(self):
        opener = Mock()
        opener.open.return_value = Response(b'abc', length=8)
        with self.assertRaises(ValueError):
            rebuild.fetch_one(self.base, self.row(), opener)
        opener.open.return_value = Response(b'defgh', status=206,
            extra={'Content-Range': 'bytes 3-7/8', 'ETag': '"changed-version"'})
        with self.assertRaises(ValueError):
            rebuild.fetch_one(self.base, self.row(), opener)
        self.assertFalse((self.base / self.row()['path']).exists())

    def test_unowned_download_partial_is_not_overwritten(self):
        target = rebuild.raw_target(self.base, self.row()['path'])
        target.parent.mkdir(parents=True)
        partial = target.with_name(target.name + '.rebuild-download-partial')
        partial.write_bytes(b'unrelated user work')
        opener = Mock()
        with self.assertRaises(ValueError):
            rebuild.fetch_one(self.base, self.row(), opener)
        opener.open.assert_not_called()
        self.assertEqual(partial.read_bytes(), b'unrelated user work')


if __name__ == '__main__':
    unittest.main()
