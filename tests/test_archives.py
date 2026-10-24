import tempfile
import gzip
from pathlib import Path
import stat
import unittest
import zipfile

from raed_agritrust.acquisition import validate_asset


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'a.zip'

    def write(self, name='data.csv', content=b'a,b\n1,2\n', symlink=False):
        with zipfile.ZipFile(self.path, 'w', zipfile.ZIP_DEFLATED) as archive:
            info = zipfile.ZipInfo(name)
            if symlink:
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, content)

    def test_complete_csv_and_bound(self):
        self.write()
        self.assertEqual(len(validate_asset(self.path, {'format':'zip'}, 1000)), 64)
        with self.assertRaisesRegex(ValueError, 'budget'):
            validate_asset(self.path, {'format':'zip'}, 1)

    def test_unsafe_paths_and_symlink(self):
        for name in ('../escape', '/absolute', 'C:drive', 'a\\b'):
            self.write(name)
            with self.assertRaisesRegex(ValueError, 'unsafe'):
                validate_asset(self.path, {'format':'zip'}, 1000)
        self.write(symlink=True)
        with self.assertRaisesRegex(ValueError, 'unsafe'):
            validate_asset(self.path, {'format':'zip'}, 1000)

    def test_invalid_html_truncation_and_crc(self):
        self.path.write_bytes(b'<html>not a zip</html>')
        with self.assertRaises(ValueError):
            validate_asset(self.path, {'format':'zip'}, 1000)

    def test_gzip_complete_crc_and_expanded_boundary(self):
        self.path.write_bytes(gzip.compress(b'a,b\n1,2\n'))
        validate_asset(self.path,{'format':'gzip'},100)
        with self.assertRaisesRegex(ValueError,'budget'):
            validate_asset(self.path,{'format':'gzip'},1)
        self.path.write_bytes(self.path.read_bytes()[:-4])
        with self.assertRaises((EOFError,OSError,ValueError)):
            validate_asset(self.path,{'format':'gzip'},100)
        self.write(content=b'UNIQUE_TEST_BYTES')
        body=self.path.read_bytes().replace(b'UNIQUE_TEST_BYTES', b'UNIQUE_BAD_BYTES!')
        self.path.write_bytes(body)
        with self.assertRaises(ValueError):
            validate_asset(self.path, {'format':'zip'}, 1000)


if __name__ == '__main__':
    unittest.main()
