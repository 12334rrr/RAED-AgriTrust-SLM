import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import locate_agris_pmc_originals as discovery
import run_agris_pmc_series as series
from run_agris_pmc_recovery import fetch_head


class AgrisPmcDiscoveryTests(unittest.TestCase):
    def test_disk_blocked_attempt_moves_to_a_new_wave_and_preserves_old_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            status = root / 'wave-metadata' / '_status.json'
            status.parent.mkdir()
            blocked = {'state': 'blocked_by_resource', 'error': series.DISK_ERROR}
            status.write_text(json.dumps({'objects': [blocked]}))
            with patch.object(series, 'INTERIM', root), patch.object(series, 'ROOT', root):
                attempt, prior = series.wave_attempt('wave')
                self.assertEqual(attempt.name, 'wave-r001')
                self.assertEqual([ref['path'] for ref in prior], ['wave-metadata/_status.json'])
                self.assertEqual(json.loads(status.read_text())['objects'], [blocked])
                finished = root / 'wave' / '_manifest.json'
                finished.parent.mkdir()
                finished.write_text('{}')
                self.assertEqual(series.wave_attempt('wave'), (finished.parent, []))

    def test_metadata_refresh_requires_whole_object_tag_at_exact_url(self):
        url = 'https://pmc-oa-opendata.s3.amazonaws.com/metadata/PMC1.1.json'
        opener = MagicMock()
        response = opener.open.return_value.__enter__.return_value
        response.status = 200
        response.geturl.return_value = url
        response.headers = {'ETag': '"' + 'a' * 32 + '"', 'Content-Length': '123',
                            'Last-Modified': 'Thu, 03 Dec 2026 06:00:00 GMT'}
        refreshed = fetch_head(opener, {'url': url, 'previous_md5': 'b' * 32})
        self.assertEqual(refreshed['metadata_md5'], 'a' * 32)
        self.assertEqual(opener.open.call_args.args[0].get_method(), 'HEAD')
        response.headers['ETag'] = '"' + 'a' * 32 + '-2"'
        with self.assertRaisesRegex(ValueError, 'whole-object'):
            fetch_head(opener, {'url': url})

    def test_exact_identifier_lookup_keeps_conflicts_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ids.csv.gz'
            with gzip.open(path, 'wt', encoding='utf-8') as out:
                out.write('DOI,PMCID\n10.1111/CASE,PMC100\n10.1111/case,PMC200\n'
                          '10.1111/case-long,PMC300\n10.1111/invalid,wrong-id\n')
            matches, invalid, scanned = discovery.read_matches(path, {'10.1111/case', '10.1111/invalid'})
            self.assertEqual(dict(matches), {'10.1111/case': {'100', '200'}})
            self.assertEqual(invalid, {'10.1111/invalid'})
            self.assertEqual(scanned, 4)

    def test_s3_selector_pins_highest_numeric_version_with_exact_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'inventory.csv.gz'
            with gzip.open(path, 'wt', encoding='utf-8') as out:
                for version, checksum in ((10, 'a' * 32), (2, 'b' * 32)):
                    out.write(f'pmc-oa-opendata,metadata/PMC100.{version}.json,2026-10-23,{checksum}\n')
            exact = discovery.select_versions({'100'}, [path])
            self.assertEqual(exact['100']['version'], 10)
            self.assertEqual(exact['100']['metadata_md5'], 'a' * 32)
