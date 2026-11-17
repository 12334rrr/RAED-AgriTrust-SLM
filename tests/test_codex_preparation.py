"""Regression checks for model-batch membership and literal pesticide provenance."""
import importlib.util
from pathlib import Path
import unittest

from raed_agritrust.data_pipeline.contract import digest

ROOT=Path(__file__).resolve().parents[1]


def script(name):
    spec=importlib.util.spec_from_file_location(name, ROOT/'scripts'/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


codex=script('run_codex_data_preparation')
tables=script('structure_pesticide_tables')


class ModelBatchTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(chunk_id='one',text='A sufficiently long exact quotation about crop roots.')]
        self.item=dict(id='one',skip=False,question='Which observation?',answer='The cited observation.',
                       decision='answer',claims=[dict(claim='crop roots',quote='exact quotation about crop roots')])

    def test_exact_quote_coordinates(self):
        passed,rejected=codex.check_generated(self.rows,dict(items=[self.item]))
        self.assertFalse(rejected)
        c=passed[0]['claims'][0]
        self.assertEqual(self.rows[0]['text'][c['start']:c['end']],c['quote'])

    def test_wrong_quote_is_quarantined(self):
        self.item['claims'][0]['quote']='a fabricated quotation about wheat'
        passed,rejected=codex.check_generated(self.rows,dict(items=[self.item]))
        self.assertFalse(passed)
        self.assertEqual(rejected[0][1],'quote_not_in_source')

    def test_missing_or_extra_id_rejected(self):
        with self.assertRaises(ValueError):codex.check_generated(self.rows,dict(items=[]))
        self.item['id']='two'
        with self.assertRaises(ValueError):codex.check_generated(self.rows,dict(items=[self.item]))

    def test_skip_preserves_reason(self):
        self.item['skip']=True
        passed,rejected=codex.check_generated(self.rows,dict(items=[self.item]))
        self.assertFalse(passed)
        self.assertEqual(rejected[0][1],'teacher_skipped')

    def test_schema_has_no_expert_grant(self):
        fields=codex.schema(True)['properties']['items']['items']['properties']
        self.assertNotIn('expert_verified',fields)
        self.assertEqual(fields['supported'],{'type':'boolean'})


class LiteralTableTests(unittest.TestCase):
    def page(self,text):return dict(content=dict(text=text,text_sha256=digest(text)))

    def test_wrapped_crop_and_restriction_are_literal(self):
        text=('Crops/situations:    Maximum      Maximum total   Latest time of\n'
              '                    individual   dose            application\n'
              'Wheat,               2            3 See footnote  Before GS 32\n'
              'rye\n'
              'Operator protection:\nDo not read this as a table cell.\n')
        rows=tables.extract(self.page(text))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['literal_columns']['0'],'Wheat, rye')
        self.assertEqual(rows[0]['literal_columns']['2'],'3 See footnote')
        for c in rows[0]['cell_spans']:self.assertEqual(text[c['start']:c['end']],c['quote'])
        self.assertNotIn('Operator protection',rows[0]['row_quote'])

    def test_hash_change_fails(self):
        p=self.page('Original page')
        p['content']['text']='Changed page'
        with self.assertRaises(ValueError):tables.extract(p)

    def test_unstructured_dose_text_not_converted(self):
        self.assertEqual(tables.extract(self.page('Maximum dose is on another page.')),[])


if __name__=='__main__':unittest.main()
