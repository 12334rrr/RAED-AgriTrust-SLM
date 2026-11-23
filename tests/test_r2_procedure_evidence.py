from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build_r2_hse_procedure_evidence as procedures


class ProcedureEvidenceTests(unittest.TestCase):
    def test_original_body_coordinates_exclude_sidebar_and_outside_text(self):
        raw = (b'<div>fixture navigation</div><!-- InstanceBeginEditable name="content" -->'
               b'<p>Retained statement by the issuing agency.</p>'
               b'<aside><p>Unrelated sidebar</p></aside><!-- InstanceEndEditable -->')
        text, (begin, end) = procedures.text_projection(raw)
        self.assertEqual(text, 'Retained statement by the issuing agency.')
        self.assertTrue(raw[begin:end].startswith(b'<p>Retained statement'))
        with self.assertRaisesRegex(ValueError, 'missing or ambiguous'):
            procedures.text_projection(raw + raw)

    def test_frozen_exact_cross_split_is_held_out(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE observations(exact TEXT, split TEXT)')
            value = 'Verbatim instructions from the issuing agency.'
            db.execute('INSERT INTO observations VALUES(?,?)', (procedures.text_hash(value), 'train'))
            self.assertEqual(procedures.near_conflict(db, dict(text=value, split='dev')), 'exact_cross_split')
