import tempfile
from pathlib import Path
import unittest
from raed_agritrust.data_pipeline.contract import file_hash
from raed_agritrust.pmc_preflight import partition


class PmcPreflightTests(unittest.TestCase):
    def test_missing_body_is_isolated_while_valid_article_continues(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);objects=[];rows=[]
            for name,body in [('valid','<body><p>Original wheat evidence.</p></body>'),('absent',''),('empty','<body/>')]:
                path=root/(name+'.xml');path.write_text('<article><front><article-meta><article-id pub-id-type="pmc">PMC1</article-id><title-group><article-title>Wheat</article-title></title-group></article-meta></front>'+body+'</article>')
                obj=dict(object_id=name,path=path.name);objects.append(obj)
                rows.append(dict(id=name,state='downloaded_verified',spec=obj,sha256=file_hash(path),bytes=path.stat().st_size))
            accepted,excluded=partition(root,objects,dict(objects=rows))
            self.assertEqual([o['object_id']for o in accepted],['valid'])
            self.assertEqual(len(excluded),2)
            self.assertTrue(all((root/o['path']).exists()for o in objects))

    def test_file_existence_cannot_bypass_verification_or_changed_hash(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);path=root/'asset.xml';path.write_text('<article/>');obj=dict(object_id='one',path=path.name)
            accepted,excluded=partition(root,[obj],dict(objects=[]));self.assertEqual(accepted,[])
            self.assertEqual(excluded[0]['reason'],'asset_not_downloaded_verified')
            state=dict(objects=[dict(id='one',state='downloaded_verified',spec=obj,sha256='a'*64,bytes=path.stat().st_size)])
            accepted,excluded=partition(root,[obj],state);self.assertEqual(accepted,[])
            self.assertEqual(excluded[0]['reason'],'verified_asset_binding_changed')
