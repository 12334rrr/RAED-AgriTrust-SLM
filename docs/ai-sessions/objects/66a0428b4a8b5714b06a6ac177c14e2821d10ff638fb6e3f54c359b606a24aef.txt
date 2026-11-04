import unittest
from raed_agritrust.pesticide_notice import file_kind,field_cues


class PesticideNoticeTests(unittest.TestCase):
    def test_container_sniffing_does_not_call_a_word_or_pdf_parser(self):
        self.assertEqual(file_kind(b'%PDF-1.7\nfixture'),'pdf')
        data=bytes.fromhex('d0cf11e0a1b11ae1')+'WordDocument'.encode('utf-16le')
        self.assertEqual(file_kind(data),'legacy_word_compound')
        for bad in (b'<html>not a notice</html>',b'plain text',bytes.fromhex('d0cf11e0a1b11ae1')+b'Excel workbook'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):file_kind(bad)

    def test_raw_text_windows_never_infer_application_dose_or_phi(self):
        text='Fixture table\nMaximum individual dose: 1 | 2 | 3\nLatest time of application: before harvest\nWithdrawal dates differ\n'
        cues=field_cues(text);self.assertEqual(len(cues),4)
        for row in cues:
            self.assertEqual(text[slice(*row['cue_span'])],row['cue']);self.assertEqual(text[slice(*row['page_text_span'])],row['text']);self.assertIsNone(row['interpreted_value']);self.assertEqual(row['expert_review_status'],'none')
        self.assertEqual(field_cues('The active concentration is 750 g/l.'),[])
        self.assertEqual(field_cues('This product has 2099 as a placeholder.'),[])

if __name__=='__main__':unittest.main()
