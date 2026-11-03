import unittest
from raed_agritrust.adi_repair import normalized,recover_page,unique_lines

class FakePage:
    def __init__(self,numeric='０\U001001b0０００９',descender=False):self.numeric=numeric;self.descender=descender
    def extract_text(self,visitor_text,visitor_operand_before):
        cm=[1,0,0,1,0,0]
        # Five columns, header + one data row.
        for x in (0,20,80,160,200,230):
            visitor_operand_before(b'm',[x,0],cm,None);visitor_operand_before(b'l',[x,30],cm,None)
        for y in (0,15,30):
            visitor_operand_before(b'm',[0,y],cm,None);visitor_operand_before(b'l',[230,y],cm,None)
        for x,y,t in ((5,22,'序号'),(25,22,'农药名称'),(85,22,'农药英文名称'),(165,22,'ADI'),(205,22,'备注'),(5,9,'１'),(25,9,'１Ｇ甲基环丙烯'),(165,9,self.numeric)):
            visitor_text(t,[1,0,0,1,x,y],None,{'/BaseFont':'fixture'},8)
        for x,t in ((85,'g'),(90,'r'),(95,'o'),(100,'w')):
            visitor_text(t,[1,0,0,1,x,8.5 if self.descender and t=='g' else 9],None,{'/BaseFont':'fixture'},8)

class ADITests(unittest.TestCase):
    def test_glyph_mapping_keeps_digits_and_decimal(self):
        self.assertEqual(normalized('１Ｇ甲基环丙烯'),'1-甲基环丙烯');self.assertEqual(normalized('０\U001001b0０００９'),'0.0009')
        self.assertEqual(normalized('GＧGA'),'G-GA')
    def test_geometry_binds_numeric_to_same_row(self):
        rows=recover_page(FakePage(),4);self.assertEqual(len(rows),1);r=rows[0]
        self.assertEqual((r['seq'],r['name_cn'],r['adi_mg_kg_bw']),(1,'1-甲基环丙烯','0.0009'))
        self.assertFalse(r['field_dose_eligible']);self.assertFalse(r['formal_R1']);self.assertEqual(r['cells'][3]['bbox'],[160,0,200,15])
    def test_descender_does_not_move_letters_to_end(self):
        self.assertEqual(recover_page(FakePage(descender=True),4)[0]['name_en_compact'],'grow')
    def test_ambiguous_numeric_never_guessed(self):
        for bad in ('','０Ｇ１','?', '０.０.１'):
            with self.assertRaises(ValueError):recover_page(FakePage(numeric=bad),4)
    def test_duplicate_grid_strokes_cluster(self):
        self.assertEqual(unique_lines([0,.388,20,20.2,80]),[0,20,80])
    def test_corrupt_legacy_table_is_not_loaded_as_knowledge(self):
        import importlib.util,tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        p=Path(__file__).resolve().parents[1]/'scripts/query_knowledge.py'
        spec=importlib.util.spec_from_file_location('query_knowledge',p);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d=root/'data/raw/standards/aqsc';d.mkdir(parents=True)
            (d/'adi_table.jsonl').write_text(json.dumps(dict(seq=47,name_cn='bad',name_en='',adi_mg_kg_bw='47',adi_note=''))+'\n')
            with patch.object(module,'REPO',root):self.assertEqual(module.load_docs(),[])
