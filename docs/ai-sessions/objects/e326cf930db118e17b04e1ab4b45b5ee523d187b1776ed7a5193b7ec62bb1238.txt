import unittest
from raed_agritrust.ilri_publication import parse
from raed_agritrust.data_pipeline.contract import text_hash

URL='https://www.ilri.org/knowledge/publications/fixture'

def page(body):
    return '<html><head><link rel="canonical" href="'+URL+'"><meta name="description" content="short…"></head><body><nav>Menu</nav><main id="content"><article class="container"><h1>Full title</h1>'+body+'</article><article><div class="text-container">Unrelated teaser</div></article></main><footer>CC BY</footer></body></html>'

def extract(source):
    return parse(source,canonical_url=URL,source_path='data/raw/fixture.html',source_sha256=text_hash(source))

class ILRIPublicationTests(unittest.TestCase):
    def test_full_abstract_and_exact_raw_spans(self):
        source=page('<div class="text-container"><p>'+('Full complete sentence. '*400)+'</p><p>Final sentence.</p></div>')
        row=extract(source)
        self.assertEqual(row['parse_status'],'fields_extracted')
        self.assertTrue(row['abstract'].endswith('Final sentence.'))
        self.assertGreater(len(row['abstract']),8000)
        self.assertNotIn('Unrelated teaser',row['abstract'])
        for field in row['fields']:
            span=field['source_span'];raw=source[span['start']:span['end']]
            self.assertEqual(raw,field['html']);self.assertEqual(text_hash(raw),span['sha256'])

    def test_meta_description_is_not_abstract(self):
        row=extract(page('<div class="citation">A citation</div>'))
        self.assertIsNone(row['abstract'])
        self.assertIn('abstract_not_unique_or_empty',row['parse_reasons'])

    def test_duplicate_or_bad_markup_not_silently_accepted(self):
        row=extract(page('<div class="text-container">One</div><div class="text-container">Two</div>'))
        self.assertIsNone(row['abstract']);self.assertEqual(row['parse_status'],'fields_need_review')
        broken=extract(page('<div class="text-container"><p>Broken</div>'))
        self.assertIn('html_structure_unresolved',broken['parse_reasons'])

    def test_footer_license_and_links_grant_nothing(self):
        row=extract(page('<div class="text-container">Source text.</div><a href="https://hdl.handle.net/10568/fixture">Record</a>'))
        self.assertEqual(row['rights']['index'],'unknown');self.assertEqual(row['formal_R1'],0)
        self.assertEqual(len(row['observed_primary_article_links']),1)

    def test_scientific_markup_flagged_and_preserved(self):
        row=extract(page('<div class="text-container">m<sup>2</sup><table><tr><td>12</td></tr></table></div>'))
        self.assertIn('scientific_media_or_quotation_structure_requires_review',row['parse_reasons'])
        self.assertIn('<sup>2</sup>',next(f['html']for f in row['fields']if f['name']=='abstract'))

    def test_wrong_canonical_held(self):
        row=extract(page('<div class="text-container">Complete.</div>').replace('href="'+URL+'"','href="'+URL+'-other"'))
        self.assertIn('canonical_identity_unresolved',row['parse_reasons'])

    def test_crlf_unicode_coordinates_and_changed_hash(self):
        source=page('<div class="text-container">第一段\r\nSecond.</div>')
        row=extract(source)
        field=next(f for f in row['fields']if f['name']=='abstract');span=field['source_span']
        self.assertEqual(source[span['start']:span['end']],field['html'])
        with self.assertRaises(ValueError):
            parse(source,canonical_url=URL,source_path='data/raw/fixture.html',source_sha256='0'*64)

if __name__=='__main__':unittest.main()
