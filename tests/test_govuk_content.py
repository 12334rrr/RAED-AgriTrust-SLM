import unittest
from raed_agritrust.govuk_content import content_path, search_paths, project


class GovukContentTests(unittest.TestCase):
    def payload(self):
        return dict(base_path='/guidance/soil', content_id='soil-id', locale='en',
                    document_type='detailed_guide', details={'body': '<h2>Soil</h2><p>Keep <b>living</b> roots.</p><script>bad()</script>'})

    def test_source_identity_and_body_pointer(self):
        row = project(self.payload(), requested_path='/guidance/soil', source_path='data/raw/test.json', source_sha256='a'*64)
        self.assertEqual(row['text'], 'Soil\nKeep living roots.')
        self.assertEqual(row['body_fields'][0]['json_pointer'], '/details/body')
        self.assertEqual(row['rights']['index'], 'unknown')
        self.assertEqual(row['formal_R1'], 0)

    def test_wrong_page_and_language_rejected(self):
        for patch in ({'base_path': '/other'}, {'locale': 'cy'}, {'content_id': None}):
            with self.assertRaises(ValueError):
                project({**self.payload(), **patch}, requested_path='/guidance/soil', source_path='x', source_sha256='a'*64)

    def test_paths_cannot_escape_host_or_inject_api_query(self):
        for value in ('https://evil.test/page', '//evil.test/page', '/a/../b', '/api/content/x', '/foo?key=bar', '/foo#bar'):
            with self.assertRaises(ValueError):
                content_path(value)
        self.assertEqual(search_paths({'results': [{'link':'https://evil.test/a'}, {'link':'/a'}, {'link':'https://www.gov.uk/b'}]}), ['/a', '/b'])

    def test_multipart_and_metadata_only(self):
        value = self.payload(); value['details'] = {'parts': [{'body':'<p>First</p>'}, {'body':'<p>Second</p>'}], 'attachments':[{'url':'https://elsewhere.test/private'}]}
        row = project(value, requested_path='/guidance/soil', source_path='x', source_sha256='a'*64)
        self.assertEqual(row['text'], 'First\n\nSecond')
        self.assertEqual(row['body_fields'][1]['json_pointer'], '/details/parts/1/body')
        self.assertEqual(row['attachments_downloaded'], 0)
        value['details'] = {}
        self.assertEqual(project(value, requested_path='/guidance/soil', source_path='x', source_sha256='a'*64)['role'], 'discovery_metadata_only')
