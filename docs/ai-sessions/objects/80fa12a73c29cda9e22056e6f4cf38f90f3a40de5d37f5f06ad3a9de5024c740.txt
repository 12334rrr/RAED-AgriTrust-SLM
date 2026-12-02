import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import replay_r1_agris_sources as replay


class AgrisReplayTests(unittest.TestCase):
    def test_exact_xml_id_and_boundaries_and_substantive_abstract_are_required(self):
        abstract = ('The field study found that the crop yield was higher in soil with mulch than in the control. '
                    'This result was measured at the research site for one season and does not establish the same '
                    'effect in other settings or for other crops.')
        raw = dict(record_id='xml-123', _source_ordinal=10, titles=[{'text': 'Crop trials', 'lang': 'en'}],
                   descriptions=[{'text': abstract, 'lang': 'en'}], languages=['en'], identifiers=[], dates=[],
                   creators=[], publishers=[], rights=[], subjects=[], dataset_header={
                       'license': ['CC-BY-4.0', 'https://creativecommons.org/licenses/by/4.0/'],
                       'rights': ['Metadata in this dataset can be freely reused.']})
        loc = dict(type='agris', path='fixture.xml', upstream_id='xml-123', position=10)
        package = {'fixture.xml': {'sha256': 'fixture'}}
        rules = json.loads(replay.RULES.read_text())['rules']
        text = replay.adapters.agris_content(raw)[0]['text']
        record = dict(upstream_locator=loc, language='en', source_hash='fixture', doc_version=replay.text_hash(text),
                      char_start=0, char_end=len(text), text=text, text_sha256=replay.text_hash(text))
        self.assertEqual(replay.evaluate_record(raw, record, package, rules), ([], 'research_abstract'))
        self.assertIn('xml_resource_identity_mismatch', replay.evaluate_record(
            dict(raw, _source_ordinal=11), record, package, rules)[0])
        self.assertIn('original_xml_text_or_span_mismatch', replay.evaluate_record(
            raw, dict(record, char_end=15), package, rules)[0])
        self.assertIn('record_rights_exception_or_unknown', replay.evaluate_record(
            dict(raw, rights=['All rights reserved']), record, package, rules)[0])
        self.assertIn('chunk_has_insufficient_abstract_context', replay.evaluate_record(
            raw, dict(record, char_end=11, text=text[:11], text_sha256=replay.text_hash(text[:11])), package, rules)[0])
