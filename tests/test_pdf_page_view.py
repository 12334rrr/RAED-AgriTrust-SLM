import json
from pathlib import Path
import tempfile
import unittest
from raed_agritrust.data_pipeline.contract import digest,file_hash,text_hash
from raed_agritrust.pdf_page_view import page_view


class PDFPageViewTests(unittest.TestCase):
    def test_page_locator_exact_spans_and_drift_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);raw=root/'data/raw/a.pdf';raw.parent.mkdir(parents=True);raw.write_bytes(b'fixture source bytes')
            output=root/'data/quarantine/pdf-pages/run/a';output.mkdir(parents=True)
            sha=file_hash(raw);text='Wheat: 10 t ha⁻¹.';page=dict(page_number=1,source_sha256=sha,parser_version='test',text=text,text_sha256=text_hash(text),visitor_text=text,fragment_mapping_exact=True,fragments=[dict(char_start=0,char_end=len(text),text=text)])
            page['page_id']=digest([sha,'test',1,text_hash(text)])
            pages=output/'pages.jsonl';pages.write_text(json.dumps(page)+'\n')
            manifest=root/'data/manifests/run/consumption.json';manifest.parent.mkdir(parents=True)
            record=dict(source_path='data/raw/a.pdf',source_sha256=sha,pages=1,output='data/quarantine/pdf-pages/run/a',pages_sha256=file_hash(pages),item_uuid='a',rights={'index':'unknown'})
            manifest.write_text(json.dumps({'records':{'a':record}}))
            result=page_view(root,'data/manifests/run/consumption.json','a',1)
            self.assertEqual(result['page']['text'],text);self.assertEqual(result['formal_R1'],0)
            with self.assertRaisesRegex(ValueError,'outside'):page_view(root,'data/manifests/run/consumption.json','a',2)
            raw.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'original hash'):page_view(root,'data/manifests/run/consumption.json','a',1)


if __name__=='__main__':unittest.main()
