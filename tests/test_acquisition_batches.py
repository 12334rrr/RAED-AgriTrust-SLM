"""Synthetic fixtures: scoped imports and immutable dashboard registration."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from raed_agritrust.dashboard.registration import register_batch
from raed_agritrust.dashboard.raw import RawReader
from raed_agritrust.dashboard.data import DashboardError
from raed_agritrust.data_pipeline.inventory import discover
from raed_agritrust.data_pipeline.pipeline import run
from raed_agritrust.data_pipeline.exports import verify_run
from raed_agritrust.data_pipeline.adapters import html_content

REPO = Path(__file__).resolve().parents[1]
CONFIG = json.loads((REPO / 'configs/data-full-unification.json').read_text())


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.raw = self.root / 'data/raw/a.jsonl'
        self.raw.parent.mkdir(parents=True)
        self.raw.write_text('{"synthetic":true}\n')
        self.spec = dict(path='data/raw/a.jsonl', adapter='jsonl', dataset='夹具[隔离:许可未知]',
                         source_id='fixture', parsed_records=1)
        self.manifest = self.root / 'data/manifests/dashboard-raw-extensions.json'

    def test_idempotent_append_preserves_old_entries_and_missing_is_reported(self):
        first = register_batch(self.root, [self.spec])
        self.assertEqual(first['added'], [self.spec['path']])
        before = self.manifest.read_bytes()
        result = register_batch(self.root, [self.spec, {**self.spec, 'path':'data/raw/missing.jsonl'}])
        self.assertEqual(result['skipped'][0]['reason'], 'file_missing')
        self.assertEqual(self.manifest.read_bytes(), before)
        extra = self.root / 'data/raw/b.jsonl'
        extra.write_text('{"synthetic":true,"second":true}\n')
        old = json.loads(before)['files'][0]
        register_batch(self.root, [{**self.spec, 'path':'data/raw/b.jsonl'}])
        payload = json.loads(self.manifest.read_text())
        self.assertEqual(payload['files'][0], old)
        self.assertEqual(len(payload['files']), 2)
        reader = RawReader(self.root, payload)
        self.assertEqual(reader.page(reader.paths['data/raw/b.jsonl'])['items'][0]['json']['second'], True)

    def test_dry_run_creates_nothing_and_changed_freeze_is_never_refreshed(self):
        result = register_batch(self.root, [self.spec], dry_run=True)
        self.assertEqual(len(result['added']), 1)
        self.assertFalse(self.manifest.exists())
        register_batch(self.root, [self.spec])
        before = self.manifest.read_bytes()
        self.raw.write_text('{"changed":true}\n')
        with self.assertRaisesRegex(ValueError, 'frozen entry differs'):
            register_batch(self.root, [self.spec])
        self.assertEqual(before, self.manifest.read_bytes())
        reader = RawReader(self.root, json.loads(before))
        with self.assertRaises(DashboardError):
            reader.page(reader.paths[self.spec['path']])

    def test_batch_validation_is_atomic_and_lock_blocks_competing_writer(self):
        register_batch(self.root, [self.spec])
        before = self.manifest.read_bytes()
        with self.assertRaises(ValueError):
            register_batch(self.root, [self.spec, {**self.spec, 'path':'data/raw/../outside'}])
        self.assertEqual(before, self.manifest.read_bytes())
        lock = self.manifest.with_suffix('.lock')
        lock.touch()
        with self.assertRaises(FileExistsError):
            register_batch(self.root, [self.spec])
        self.assertTrue(lock.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX acquisition lock")
    def test_parallel_dashboard_writers_append_each_registered_asset(self):
        specs = []
        for index in range(8):
            path = self.root / f"data/raw/batch-{index}.jsonl"
            path.write_text('{"synthetic":true}\n')
            specs.append({**self.spec, "path": path.relative_to(self.root).as_posix()})
        with ThreadPoolExecutor(max_workers=8) as workers:
            results = list(workers.map(lambda spec: register_batch(
                self.root, [spec], preserve_existing=True, wait=True), specs))
        self.assertEqual(sum(len(result["added"]) for result in results), len(specs))
        frozen = json.loads(self.manifest.read_text())["files"]
        self.assertEqual({entry["path"] for entry in frozen}, {spec["path"] for spec in specs})


class ArticleProfileTests(unittest.TestCase):
    def test_scoped_body_keeps_preface_tables_negation_and_raw_offsets(self):
        raw = ('<html><head><meta name="ArticleTitle" content="合成小麦技术夹具">'
               '<meta name="PubDate" content="2026-10-24"></head>'
               '<p>导航 农机推广站</p><div class="detail-content extra">'
               '<p>前提：小麦种植须核查土壤条件，不得忽略适用范围。</p>'
               '<div><h2>数据</h2><table><tr><td>1.5 m²</td><td>不得换成15</td></tr></table></div>'
               '</div><p>页脚 农机站机构列表</p></html>')
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'doc.html'
            p.write_text(raw)
            content, meta, kind, original = html_content(p, 'https://nynct.xinjiang.gov.cn/test', None, profile='xinjiang-gov-article-v1')
            self.assertEqual(original, raw)
            self.assertNotIn('导航', content['text'])
            self.assertNotIn('页脚', content['text'])
            self.assertIn('前提', content['text'])
            self.assertIn('1.5 m²', content['text'])
            self.assertIn('不得换成15', content['text'])
            self.assertEqual(content['title'], '合成小麦技术夹具')
            span = meta['html_body_span']
            self.assertTrue(raw[span['start']:span['end']].startswith('<p>前提'))
            self.assertTrue(raw[span['start']:span['end']].endswith('</div>'))

    def test_missing_duplicate_or_unclosed_body_never_falls_back_to_chrome(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'doc.html'
            for raw in ('<p>只有导航 农机站</p>', '<div class="detail-content"><p>未闭合</p>',
                        '<div class="detail-content">甲</div><div class="detail-content">乙</div>'):
                p.write_text(raw)
                with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'container'):
                    html_content(p, None, None, profile='xinjiang-gov-article-v1')


class ScopedInputTests(unittest.TestCase):
    def test_selection_rejects_missing_duplicates_traversal_and_unhandled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / 'data/raw/discovered/a.html'
            p.parent.mkdir(parents=True)
            p.write_text('<p>synthetic</p>')
            cfg = deepcopy(CONFIG)
            cfg['inputs'].update(selected_paths=['data/raw/discovered/a.html'])
            self.assertEqual([e['path'] for _, e in discover(root, cfg)], ['data/raw/discovered/a.html'])
            for selected in ([], ['data/raw/discovered/a.html']*2, ['data/raw/no'], ['data/raw/../outside'], ['README.md'], [None]):
                cfg['inputs']['selected_paths'] = selected
                with self.subTest(selected=selected), self.assertRaises(ValueError):
                    list(discover(root, cfg))

    def test_scoped_run_completes_only_declared_inputs_without_legacy_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / 'data/raw/discovered/a.html'
            p.parent.mkdir(parents=True)
            p.write_text('<html><h1>合成夹具</h1><p>小麦种植应根据土壤条件合理灌溉并保持田间管理。</p></html>')
            (p.parent / 'outside.html').write_text('<html><p>excluded</p></html>')
            schemas = root / 'docs/data'
            schemas.mkdir(parents=True)
            for src in (REPO / 'docs/data').glob('*.schema.json'):
                (schemas / src.name).write_bytes(src.read_bytes())
            cfg = deepcopy(CONFIG)
            cfg['inputs'].update(selected_paths=['data/raw/discovered/a.html'], source_ledgers=[], provenance_logs=[])
            cfg['execution'].update(min_free_disk_gib=0, sqlite_cache_mib=8)
            config = root / 'batch.json'
            config.write_text(json.dumps(cfg))
            state = dict(processing_sha256='fixture', git_sha='fixture', dirty_diff_sha256='fixture')
            with patch('raed_agritrust.data_pipeline.pipeline.code_state', return_value=state), patch('raed_agritrust.data_pipeline.inventory.code_state', return_value=state):
                result = run(root, config, 'fixture-batch')
            self.assertEqual(result['scope'], 'selected_primary_inputs')
            self.assertEqual(result['validation']['input_records'], 1)
            self.assertEqual(result['r4_migration']['status'], 'skipped_outside_selected_batch')
            self.assertEqual(result['counts']['formal_index_chunks'], 0)
            destination = root / 'data/processed/full-unification/fixture-batch'
            self.assertTrue((destination / 'COMPLETED').exists())
            self.assertTrue(verify_run(root, destination)['passed'])
            before = (destination / 'dataset_manifest.json').read_bytes()
            with self.assertRaisesRegex(ValueError, 'immutable'):
                run(root, config, 'fixture-batch')
            self.assertEqual(before, (destination / 'dataset_manifest.json').read_bytes())


if __name__ == '__main__':
    unittest.main()
