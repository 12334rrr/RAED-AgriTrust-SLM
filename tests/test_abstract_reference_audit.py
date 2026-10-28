"""The repair verifier must bind source XML, approved coverage and metadata."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from raed_agritrust.auto_release.abstract_boundaries import repair
from raed_agritrust.auto_release.abstract_release import reference_audit
from raed_agritrust.data_pipeline.contract import digest, file_hash, text_hash


class AbstractReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.path=self.root/'source.xml'
        parent=ET.Element('Dataset');item=ET.SubElement(parent,'{http://purl.org/dc/dcmitype/}BibliographicResource',{'{http://www.w3.org/XML/1998/namespace}id':'fixture'})
        ET.SubElement(item,'{http://purl.org/dc/elements/1.1/}title').text='Synthetic title'
        abstract='The oils were used at various \nconcentrations. The crops grew.'
        ET.SubElement(item,'{http://purl.org/dc/elements/1.1/}description').text=abstract
        self.path.write_bytes(ET.tostring(parent));text='Synthetic title\n\n'+abstract
        row=dict(record_id='r',doc_id='d',doc_version=text_hash(text),source_hash=file_hash(self.path),
                 upstream_locator=dict(type='agris',path='source.xml',position=0,upstream_id='fixture'),
                 rights_decision_ref='metadata-only',split='test',quality_decision_ref='q',chunker_version='old-fixture')
        self.rows=[]
        for a,b in [(0,56),(47,len(text))]:
            sha=text_hash(text[a:b]);self.rows.append(dict(row,text=text[a:b],text_sha256=sha,char_start=a,char_end=b,
                chunk_id=digest(['d',text_hash(text),'old-fixture',a,b,sha])))
        self.new=repair(self.rows)

    def test_original_xml_and_approved_coverage_verified_independently(self):
        result=reference_audit(self.root,self.rows,self.new)
        self.assertEqual(result['status'],'passed')
        self.assertEqual(result['complete_parents'],1)
        self.assertEqual(result['revised_chunks'],1)

    def test_source_drift_and_parent_identity_are_rejected(self):
        old=deepcopy(self.rows);old[0]['upstream_locator']['upstream_id']='other'
        with self.assertRaises(ValueError):reference_audit(self.root,old,self.new)
        self.path.write_bytes(self.path.read_bytes()+b' ')
        with self.assertRaises(ValueError):reference_audit(self.root,self.rows,self.new)

    def test_span_rights_and_lineage_mutations_are_rejected(self):
        mutations=[('rights_decision_ref','full-text'),('split','train'),('text','fabricated'),
                   ('content_completeness','parent_fragment'),('quality_decision_ref','forged')]
        for field,value in mutations:
            changed=deepcopy(self.new);changed[0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):reference_audit(self.root,self.rows,changed)
        changed=deepcopy(self.new);changed[0]['boundary_repair']['original_chunk_ids']=[]
        with self.assertRaises(ValueError):reference_audit(self.root,self.rows,changed)
        bad=deepcopy(self.rows);bad[1]['char_end']+=10
        bad[1]['chunk_id']=digest([bad[1]['doc_id'],bad[1]['doc_version'],bad[1]['chunker_version'],
                                  bad[1]['char_start'],bad[1]['char_end'],bad[1]['text_sha256']])
        changed=deepcopy(self.new);lineage=changed[0]['boundary_repair']
        lineage['original_chunk_ids']=sorted(r['chunk_id']for r in bad)
        changed[0]['quality_decision_ref']=digest(dict(boundary_repair=lineage,start=0,end=changed[0]['char_end'],decision='approved_coverage_preserved_boundary_only'))
        with self.assertRaises(ValueError):reference_audit(self.root,bad,changed)

    def test_missing_old_coverage_cannot_be_extended_from_raw_source(self):
        # Full XML is available, but rights/quality approval only covered part.
        with self.assertRaisesRegex(ValueError,'unapproved source extension'):
            reference_audit(self.root,self.rows[:1],self._rebind_lineage_to_first_only())

    def _rebind_lineage_to_first_only(self):
        changed=deepcopy(self.new);row=changed[0];lineage=row['boundary_repair']
        lineage['original_chunk_ids']=[self.rows[0]['chunk_id']]
        row['quality_decision_ref']=digest(dict(boundary_repair=lineage,start=row['char_start'],end=row['char_end'],decision='approved_coverage_preserved_boundary_only'))
        return changed


if __name__=='__main__':unittest.main()
