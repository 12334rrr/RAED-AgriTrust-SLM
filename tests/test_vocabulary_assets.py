from pathlib import Path
import tempfile
import unittest
import zipfile
from raed_agritrust.vocabulary_assets import parse_line,build_graph,query_labels,SKOS,XL
from raed_agritrust.data_pipeline.contract import file_hash


class VocabularyTests(unittest.TestCase):
    def test_lexical_literals_blank_nodes_and_comments(self):
        row=parse_line('<https://a> <https://p> "wheat\\n小麦 \\U0001F33E"@zh . # comment')
        self.assertEqual(row[2],'wheat\n小麦 🌾');self.assertEqual(row[4],'zh')
        self.assertEqual(parse_line('_:b1 <https://p> _:b2 .')[3],'blank')
        self.assertIsNone(parse_line('# harmless'))
        for line in ('<relative> <https://p> <https://o> .','<https://a> <https://p> "\\q" .','<https://a> <https://p> "\\uD800" .','@prefix x: <https://a> .'):
            with self.assertRaises(ValueError):parse_line(line)

    def test_reified_labels_relations_and_language_boundary(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'a.zip';db=Path(temp)/'graph.sqlite'
            text=f'<https://c1> <{XL}prefLabel> <https://l1> .\n<https://l1> <{XL}literalForm> "小麦"@zh .\n<https://c1> <{SKOS}broader> <https://c2> .\n<https://c1> <{SKOS}prefLabel> "Wheat"@en .\n<https://c1> <{SKOS}prefLabel> "Weizen"@de .\n'
            with zipfile.ZipFile(path,'w') as z:z.writestr('core.nt',text.encode())
            summary=build_graph(path,db,expanded_max=10000)
            review=dict(database_sha256=file_hash(db),source_sha256=file_hash(path),rights_by_language={'zh':{'index':'yes'}})
            result=query_labels(db,'小麦','zh',review=review)
            self.assertEqual(summary['triples'],5);self.assertEqual(summary['label_rows'],3)
            self.assertEqual(result['records'][0]['literal_line'],2)
            self.assertEqual(result['records'][0]['relations'][0][1],'https://c2')
            with self.assertRaisesRegex(ValueError,'rights'):query_labels(db,'Weizen','de')
            with self.assertRaisesRegex(ValueError,'rights'):query_labels(db,'小麦','zh')
            review['database_sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'hash'):query_labels(db,'小麦','zh',review=review)


if __name__=='__main__':unittest.main()
