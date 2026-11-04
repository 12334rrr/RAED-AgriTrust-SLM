import unittest
from copy import deepcopy
from scripts.canonicalize_hse_notice_pages import canonicalize
from raed_agritrust.data_pipeline.contract import digest


class CanonicalNoticeTests(unittest.TestCase):
    def fixture(self):
        text='Maximum individual dose: unknown\n'
        page=dict(page_id='content-p',notice_key='notice-one',source_url='https://example.invalid/one',raw_file={'sha256':'same-raw'},pdf_file={'sha256':'same-pdf'},pdf_page=1,text=text,text_sha256=digest(text),formal_R4=False)
        cue=dict(page_id='content-p',notice_key='notice-one',source_url=page['source_url'],raw_file=page['raw_file'],pdf_file=page['pdf_file'],target_id='one',item_sha256='x',review={},pdf_page=1,page_text_sha256=digest(text),page_text_span=[0,len(text)-1],cue_span=[0,23],text=text[:-1],cue=text[:23],formal_R4=False)
        return page,cue

    def test_same_source_content_retains_separate_notice_relations(self):
        p,c=self.fixture();p2=dict(p,notice_key='notice-two',source_url='https://example.invalid/two');c2=dict(c,notice_key='notice-two',source_url=p2['source_url'],target_id='two')
        pages,links,cues=canonicalize([p,p2],[c,c2]);self.assertEqual((len(pages),len(links),len(cues)),(1,2,1));self.assertEqual(len(next(iter(cues.values()))['source_occurrences']),2)
        self.assertEqual({r['notice_key']for r in links.values()},{'notice-one','notice-two'})

    def test_changed_page_text_or_duplicate_occurrence_fails(self):
        p,c=self.fixture()
        with self.assertRaises(ValueError):canonicalize([p,dict(p,text='changed')],[c])
        with self.assertRaises(ValueError):canonicalize([p,p],[c])
        with self.assertRaises(ValueError):canonicalize([dict(p,text_sha256='wrong')],[c])

    def test_changed_cue_span_or_missing_notice_relation_fails(self):
        p,c=self.fixture()
        with self.assertRaises(ValueError):canonicalize([p],[dict(c,cue='changed')])
        with self.assertRaises(ValueError):canonicalize([p],[dict(c,notice_key='missing')])
        with self.assertRaises(ValueError):canonicalize([p],[c,c])

if __name__=='__main__':unittest.main()
