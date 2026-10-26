from pathlib import Path
import tempfile,unittest
from raed_agritrust.auto_release.consolidated import selection_database,register,selected
from raed_agritrust.data_pipeline.contract import text_hash


class ConsolidatedIndexTests(unittest.TestCase):
    def row(self,cid='a',text='Wheat crop evidence.',split='train',family='family',group='group'):
        return dict(chunk_id=cid,doc_id='doc',record_id='record',source_id='source',source_hash='a'*64,source_family=family,split_group_id=group,upstream_locator={'path':'data/raw/example.xml'},char_start=0,char_end=len(text),text=text,text_sha256=text_hash(text),split=split)

    def test_exact_duplicate_keeps_one_without_losing_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=selection_database(Path(tmp)/'test.sqlite');register(db,self.row(),'cohort-a',0);register(db,self.row(cid='b'),'cohort-b',0)
            self.assertEqual(len(list(selected(db))),1);self.assertEqual(db.execute('SELECT COUNT(*) FROM members').fetchone()[0],2);db.close()

    def test_exact_cross_split_quarantines_both_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=selection_database(Path(tmp)/'test.sqlite');register(db,self.row(),'a',0);register(db,self.row(cid='b',split='test',family='another',group='another'),'b',0)
            self.assertEqual(list(selected(db)),[]);db.close()

    def test_frozen_family_or_group_conflict_quarantines_entire_cluster(self):
        for same_family in (True,False):
            with self.subTest(same_family=same_family),tempfile.TemporaryDirectory() as tmp:
                db=selection_database(Path(tmp)/'test.sqlite');register(db,self.row(),'a',0);register(db,self.row(cid='b',text='Different soil evidence.',split='test',family='family' if same_family else 'other',group='other' if same_family else 'group'),'b',0)
                self.assertEqual(list(selected(db)),[]);db.close()

    def test_identity_collision_and_missing_provenance_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=selection_database(Path(tmp)/'test.sqlite');register(db,self.row(),'a',0)
            with self.assertRaisesRegex(ValueError,'different text'):register(db,self.row(text='Different evidence.'),'b',0)
            row=self.row(cid='c');del row['source_hash']
            with self.assertRaisesRegex(ValueError,'incomplete'):register(db,row,'b',0)
            db.close()
