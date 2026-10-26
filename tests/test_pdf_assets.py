import json
from pathlib import Path
import tempfile
from types import ModuleType,SimpleNamespace
import unittest
from unittest.mock import patch

from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.pdf_assets import extract,matrix


class PDFAssetsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/'source.pdf';self.path.write_bytes(b'%PDF-1.4\nfixture')
        package=self.root/'library';package.mkdir();(package/'__init__.py').write_text('# isolated test double, not a real PDF parser')
        self.module=ModuleType('pypdf');self.module.__version__='6.10.0';self.module.__file__=str(package/'__init__.py')
        self.filters=ModuleType('pypdf.filters')
        for name in ('MAX_DECLARED_STREAM_LENGTH','MAX_ARRAY_BASED_STREAM_OUTPUT_LENGTH','JBIG2_MAX_OUTPUT_LENGTH','LZW_MAX_OUTPUT_LENGTH','RUN_LENGTH_MAX_OUTPUT_LENGTH','ZLIB_MAX_OUTPUT_LENGTH'):setattr(self.filters,name,100)
        self.addCleanup(patch.stopall)
        patch.dict('sys.modules',{'pypdf':self.module,'pypdf.filters':self.filters}).start()

    def page(self,text='Wheat yield 10 t ha⁻¹.\n',visitor=None,contents=b'BT ET'):
        def extract_text(**kwargs):
            if 'visitor_text' in kwargs:
                kwargs['visitor_text'](text if visitor is None else visitor,[1,0,0,1,0,0],[1,0,0,1,30,40],{'/BaseFont':'/Times'},12)
            return text
        return SimpleNamespace(get_contents=lambda:SimpleNamespace(get_data=lambda:contents),extract_text=extract_text)

    def reader(self,page):self.module.PdfReader=lambda *a,**k:SimpleNamespace(is_encrypted=False,pages=[page],page_labels=['iv'])

    def test_exact_page_and_fragment_keep_numeric_unicode_and_position(self):
        self.reader(self.page());output=self.root/'out'
        result=extract(self.path,output,expected_sha256=file_hash(self.path))
        row=json.loads((output/'pages.jsonl').read_text())
        self.assertEqual(row['text'],'Wheat yield 10 t ha⁻¹.\n')
        self.assertEqual(row['page_label'],'iv');self.assertTrue(row['fragment_mapping_exact'])
        f=row['fragments'][0];self.assertEqual(row['visitor_text'][f['char_start']:f['char_end']],f['text'])
        self.assertEqual(result['formal_R1'],0);self.assertFalse(row['consultation_eligible'])
        with self.assertRaises(FileExistsError):extract(self.path,output,expected_sha256=file_hash(self.path))

    def test_nonmatching_visitor_not_claimed_as_exact(self):
        self.reader(self.page(visitor='different representation'))
        result=extract(self.path,self.root/'out',expected_sha256=file_hash(self.path))
        self.assertEqual(result['exact_fragment_mapping_pages'],0)

    def test_source_version_budgets_and_nonfinite_geometry_fail(self):
        self.reader(self.page(contents=b'x'*20))
        with self.assertRaisesRegex(ValueError,'hash'):extract(self.path,self.root/'wrong',expected_sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'budget'):extract(self.path,self.root/'large',expected_sha256=file_hash(self.path),stream_max=10)
        with self.assertRaisesRegex(ValueError,'version'):extract(self.path,self.root/'version',expected_sha256=file_hash(self.path),required_version='unknown')
        with self.assertRaisesRegex(ValueError,'nonfinite'):matrix([1,0,0,1,float('nan'),0])

    def test_absent_page_content_is_a_preserved_empty_page(self):
        def forbidden(**kwargs):raise AssertionError('blank page extraction must not enter the layout parser')
        self.reader(SimpleNamespace(get_contents=lambda:None,extract_text=forbidden));result=extract(self.path,self.root/'blank',expected_sha256=file_hash(self.path));row=json.loads((self.root/'blank/pages.jsonl').read_text())
        self.assertEqual(row['text'],'');self.assertEqual(row['fragments'],[]);self.assertTrue(row['content_stream_absent']);self.assertEqual(result['pages'],1);self.assertEqual(result['empty_or_scan_candidate_pages'],[1])

    def test_encryption_does_not_become_a_blank_page_workaround(self):
        self.module.PdfReader=lambda *a,**k:SimpleNamespace(is_encrypted=True)
        with self.assertRaisesRegex(ValueError,'encrypted PDF'):extract(self.path,self.root/'encrypted',expected_sha256=file_hash(self.path))


if __name__=='__main__':unittest.main()
