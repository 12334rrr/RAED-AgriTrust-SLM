import gzip
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import locate_agris_pmc_originals as discovery


class AgrisPmcDiscoveryTests(unittest.TestCase):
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
