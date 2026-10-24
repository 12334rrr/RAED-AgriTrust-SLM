from io import StringIO
import csv
import tempfile
from pathlib import Path
import unittest
import zipfile
from raed_agritrust.statistics_assets import build_table,query_table


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'a.zip';self.destination=Path(self.temp.name)/'out.sqlite'

    def write(self,rows):
        text=StringIO(newline='');writer=csv.writer(text);writer.writerows(rows)
        with zipfile.ZipFile(self.path,'w') as z:z.writestr('all.csv',text.getvalue().encode('utf-8-sig'))

    def test_exact_codes_multiline_precision_missing_and_flags(self):
        self.write([['Area','Item','Element','Year','Unit','Value','Flag','Note','Area Code'],
                    ['China','Wheat','Yield','2024','kg/ha','0001.2300','E','quoted, note\nline 2','001'],
                    ['China','Wheat','Yield','2023','kg/ha','','M','missing','001']])
        summary=build_table(self.path,self.destination,expanded_max=10000)
        result=query_table(self.destination,filters={'Year':'2024'})
        self.assertEqual(summary['rows'],2)
        self.assertEqual(summary['observation_rows'],2)
        self.assertEqual(summary['formal_R1'],0)
        self.assertEqual(result['records'][0]['fields']['Value'],'0001.2300')
        self.assertEqual(result['records'][0]['fields']['Area Code'],'001')
        self.assertEqual(result['records'][0]['fields']['Note'],'quoted, note\nline 2')
        self.assertEqual(query_table(self.destination,filters={'Year':'2023'})['records'][0]['fields']['Flag'],'M')
        with self.assertRaises(FileExistsError):build_table(self.path,self.destination,expanded_max=10000)

    def test_bad_schema_or_record_does_not_publish(self):
        for rows in ([['Bad\x00header'],['1']],[['Area','Value'],['China','1','unexpected']]):
            self.write(rows)
            with self.assertRaises(ValueError):build_table(self.path,self.destination,expanded_max=10000)
            self.assertFalse(self.destination.exists())

    def test_nonfinite_retained_but_flagged_and_query_is_parameterized(self):
        self.write([['Area','Value'],['x','NaN'],['z','1.25']])
        summary=build_table(self.path,self.destination,expanded_max=10000)
        self.assertEqual(summary['invalid_numeric_values'],1)
        self.assertEqual(query_table(self.destination,filters={'Area':"x' OR 1=1 --"})['records'],[])

    def test_codebook_separate_and_explicit_legacy_encoding(self):
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr('codes.csv',b"Area\r\nC\xf4te d'Ivoire\r\n")
            z.writestr('all.csv',b'Area,Year,Value\r\nExample,2024,1\r\n')
        with self.assertRaises(UnicodeDecodeError):build_table(self.path,self.destination,expanded_max=10000)
        result=build_table(self.path,self.destination,expanded_max=10000,encodings={'codes.csv':'cp1252'})
        self.assertEqual(result['rows'],2);self.assertEqual(result['observation_rows'],1)
        self.assertEqual(query_table(self.destination,filters={'Area':"Côte d'Ivoire"})['records'][0]['fields']['Area'],"Côte d'Ivoire")

    def test_duplicate_codebook_columns_preserve_ordinal_values(self):
        self.write([['Group','Group'],['001','Children']])
        result=build_table(self.path,self.destination,expanded_max=10000)
        row=query_table(self.destination,filters={})['records'][0]
        self.assertEqual([x['value'] for x in row['fields_by_position']],['001','Children'])
        self.assertEqual(result['observation_rows'],0)


if __name__=='__main__':unittest.main()
