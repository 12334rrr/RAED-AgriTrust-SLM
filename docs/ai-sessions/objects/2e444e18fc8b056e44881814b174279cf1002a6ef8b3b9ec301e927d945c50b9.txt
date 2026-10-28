import unittest

from raed_agritrust.govuk_guidance_review import OGL, review


class GuidancePurposeReviewTests(unittest.TestCase):
    def fixture(self):
        body = '<p>' + 'Farms keep soil records for each field and retain their original inspection dates. ' * 4 + '</p>'
        payload = dict(content_id='synthetic-id', base_path='/guidance/synthetic-soil', locale='en',
                       document_type='guidance', title='Synthetic farm soil records',
                       public_updated_at='2026-10-01T00:00:00Z', first_published_at='2020-01-01T00:00:00Z',
                       withdrawn_notice=None, details={'body': body, 'national_applicability': {'England': True}},
                       links={'primary_publishing_organisation': [dict(document_type='organisation', title='Synthetic department',
                              base_path='/government/organisations/synthetic', withdrawn=False,
                              details={'organisation_govuk_status': {'status': 'live'}})]})
        return payload, body

    def run_review(self, payload, body, *, licence=OGL, url='https://www.gov.uk/guidance/synthetic-soil'):
        page = f'<link rel="canonical" href="{url}"><a rel="license" href="{licence}">Licence</a>{body}'
        return review(payload, page, canonical_url='https://www.gov.uk/guidance/synthetic-soil', checked_at='2026-10-28T00:00:00+08:00')

    def test_specific_edition_keeps_nations_and_grants_index_only(self):
        p, body = self.fixture()
        result = self.run_review(p, body)
        self.assertTrue(result['purposes']['index']['eligible'])
        self.assertEqual(result['national_applicability'], {'England': True})
        self.assertEqual(result['formal_R1'], 0)
        self.assertFalse(result['human_review_performed'])
        for purpose in ('train', 'distill', 'external_teacher', 'redistribute'):
            self.assertFalse(result['purposes'][purpose]['eligible'])

    def test_wrong_licence_or_other_landing_cannot_launder_api_body(self):
        p, body = self.fixture()
        for options in ({'licence': OGL.replace('/3/', '/2/')}, {'url': 'https://www.gov.uk/guidance/other'}):
            self.assertFalse(self.run_review(p, body, **options)['purposes']['index']['eligible'])
        self.assertFalse(self.run_review(p, '<p>Different edition</p>')['purposes']['index']['eligible'])

    def test_withdrawal_future_date_and_unverified_publisher_are_quarantined(self):
        for mutate in (lambda p: p.update(withdrawn_notice={'explanation': 'withdrawn'}),
                       lambda p: p.update(public_updated_at='2030-01-01T00:00:00Z'),
                       lambda p: p['links'].update(primary_publishing_organisation=[])):
            p, body = self.fixture()
            mutate(p)
            self.assertFalse(self.run_review(p, body)['purposes']['index']['eligible'])

    def test_body_exemptions_and_veterinary_doses_never_inherit_footer_permission(self):
        for addition in ('<p>Third-party copyright applies.</p>', '<table><tr><td>soil</td></tr></table>',
                         '<blockquote>Quoted farm instructions.</blockquote>', '<p>Veterinary dosage: 5 mg.</p>',
                         '<p>Contact the named person.</p>', '<p>Glyphosate spraying instructions.</p>'):
            p, body = self.fixture()
            p['details']['body'] += addition
            self.assertFalse(self.run_review(p, body + addition)['purposes']['index']['eligible'])

    def test_guide_requires_every_part_of_the_same_edition(self):
        p, body = self.fixture()
        p['details'] = {'parts': [{'body': body}, {'body': '<p>Additional rural field conditions.</p>'}]}
        result = self.run_review(p, body)
        self.assertIn('api_narrative_not_exact_in_landing', result['purposes']['index']['reason_codes'])

    def test_agricultural_title_does_not_turn_an_attachment_portal_into_knowledge(self):
        p, body = self.fixture()
        body = '<p>' + 'Information notes provide further guidance for unusual seasonal events. ' * 4 + '</p>'
        p['details'] = {'body': body, 'attachments': [{'title': 'Synthetic attachment'}]}
        result = self.run_review(p, body)
        self.assertIn('insufficient_agricultural_narrative', result['purposes']['index']['reason_codes'])
        self.assertIn('attachment_landing_not_substantive_guidance', result['purposes']['index']['reason_codes'])


if __name__ == '__main__':
    unittest.main()
