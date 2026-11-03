from copy import deepcopy
import unittest
from raed_agritrust.data_pipeline.contract import text_hash,normalize
from raed_agritrust.language_reconciliation import reconcile,agris_ranges

class LanguageTests(unittest.TestCase):
    def make(self,title,abstract,title_lang=None,abstract_lang='eng'):
        body=normalize(title)+'\n\n'+normalize(abstract)
        p=dict(content={'text':body},metadata={'titles':[{'text':title,'lang':title_lang}], 'abstracts':[{'text':abstract,'lang':abstract_lang}]},upstream_locator={'type':'agris'})
        c=dict(chunk_id='c',text=body,char_start=0,char_end=len(body),doc_version=text_hash(body))
        return p,c
    def test_native_title_does_not_erase_tagged_english_abstract(self):
        p,c=self.make('Исследование урожая пшеницы','Wheat yield responds to irrigation and fertilizer under field conditions.')
        r=reconcile(p,c)
        self.assertTrue(r['mixed_field_scripts']);self.assertGreater(r['readable_tagged_chars'],40)
        self.assertIsNone(r['resolved_language']);self.assertEqual(r['segments'][1]['language_from_compatible_source_tag'],'en')
        self.assertFalse(r['language_gold_verified'])
    def test_declared_chinese_field_provides_new_scoped_language(self):
        p,c=self.make('Rice trial','水稻灌溉与农业种植条件研究显示不同田间管理具有不同效果。',abstract_lang='zho')
        c.update(char_start=len('Rice trial\n\n'),text=p['metadata']['abstracts'][0]['text'])
        r=reconcile(p,c);self.assertEqual(r['resolved_language'],'zh');self.assertEqual(r['segments'][0]['chunk_span'],[0,len(c['text'])])
    def test_english_metadata_with_chinese_in_body_needs_review(self):
        p,c=self.make('Soil trial','Soil nutrient responses in farmland 锛锛锛锛锛锛锛锛 show unusual conditions.')
        r=reconcile(p,c);self.assertIn('other_script_inside_english_field',r['segments'][1]['review_reasons']);self.assertIsNone(r['segments'][1]['language_from_compatible_source_tag'])
    def test_script_alone_does_not_identify_language(self):
        p,c=self.make('','Исследование пшеницы и урожайности.',abstract_lang=None)
        # The no-title representation has no leading separator in frozen content.
        p['metadata']['titles']=[];p['content']['text']=c['text']=p['metadata']['abstracts'][0]['text'];c['char_end']=len(c['text']);c['doc_version']=text_hash(c['text'])
        r=reconcile(p,c);self.assertIsNone(r['resolved_language']);self.assertEqual(r['segments'][0]['coarse_script'],'cyrillic')
    def test_nfkc_is_not_silently_used_for_original_offsets(self):
        p,c=self.make('２０１９年水稻试验','水稻灌溉研究显示田间条件影响产量和生长。',title_lang='zho',abstract_lang='zho')
        r=reconcile(p,c);self.assertEqual(r['segments'][1]['parent_span'][0],len('２０１９年水稻试验\n\n'))
        self.assertEqual(r['segments'][1]['coordinate_system'],'original_unicode_characters')
    def test_parent_field_and_chunk_drift_fail(self):
        p,c=self.make('Rice title','A sufficiently long English abstract on rice yield.')
        q=deepcopy(p);q['metadata']['abstracts'][0]['text']='changed'
        with self.assertRaises(ValueError):reconcile(q,c)
        c['text']='changed'
        with self.assertRaises(ValueError):reconcile(p,c)
    def test_wiki_latin_quote_not_automatically_english(self):
        p,c=self.make('Book citation','A bibliographic reference in a Chinese article.')
        p['upstream_locator']['type']='wiki_parsed_prose'
        r=reconcile(p,c);self.assertIsNone(r['resolved_language']);self.assertEqual(r['status'],'non_agris_field_mapping_pending')
    def test_chinese_parser_markers_do_not_make_english_wiki_chinese(self):
        from raed_agritrust.language_reconciliation import mask_wiki_markers
        p,c=self.make('[未展开模板：Infobox crop]','Wheat yield responds to irrigation and soil nutrient conditions.[参考123]')
        p['upstream_locator']=dict(type='wiki_parsed_prose',path='data/raw/wikipedia/enwiki/snapshot.xml.bz2')
        p['metadata'].update(language='en',canonical_url='https://en.wikipedia.org/w/index.php?curid=1',wiki_derivation={'original_parent_ref':{'language':'en'}})
        clean,spans=mask_wiki_markers(c['text']);self.assertEqual(len(clean),len(c['text']));self.assertEqual(len(spans),2)
        r=reconcile(p,c);self.assertEqual(r['resolved_language'],'en');self.assertEqual(r['status'],'wiki_parser_marker_reconciled')
        self.assertFalse(r['language_gold_verified'])

    def wiki_row(self,text):
        p,c=self.make('',text)
        p['metadata']['titles']=[];p['content']['text']=c['text']=text;c['char_end']=len(text);c['doc_version']=text_hash(text)
        p['upstream_locator']=dict(type='wiki_parsed_prose',path='data/raw/wikipedia/enwiki/snapshot.xml.bz2')
        p['metadata'].update(language='en',canonical_url='https://en.wikipedia.org/w/index.php?curid=1',wiki_derivation={'original_parent_ref':{'language':'en'}})
        c.update(source_family='f',split='train')
        return p,c

    def test_embedded_foreign_name_does_not_erase_english_prose_or_get_translated(self):
        from raed_agritrust.scoped_fields import annotate_scopes
        text='Rice production in Japan includes 日本の棚田百選一覧 among local names. Irrigation affects crop yield.[参考16]'
        p,c=self.wiki_row(text);r=reconcile(p,c)
        self.assertEqual(r['status'],'wiki_partial_body_scope_recorded');self.assertIsNone(r['resolved_language'])
        self.assertEqual(r['excluded_non_latin_tokens'][0]['surface'],'日本の棚田百選一覧')
        self.assertGreater(r['readable_tagged_chars'],70);r['text_sha256']=text_hash(text)
        fields=annotate_scopes(c,r)
        self.assertTrue(fields['scopes']);self.assertFalse(r['language_gold_verified'])
        for scope in fields['scopes']:
            for excluded in r['excluded_non_latin_tokens']:
                a,b=scope['scope_chunk_span'];lo,hi=excluded['chunk_span'];self.assertTrue(b<=lo or a>=hi)

    def test_wiki_chinese_edition_latin_bibliography_is_not_promoted_to_english(self):
        p,c=self.wiki_row('Agronomy textbook citation published by an international agricultural publisher.')
        p['upstream_locator']['path']='data/raw/wikipedia/zhwiki/snapshot.xml.bz2';p['metadata'].update(language='zh',canonical_url='https://zh.wikipedia.org/w/index.php?curid=1',wiki_derivation={'original_parent_ref':{'language':'zh'}})
        r=reconcile(p,c);self.assertIsNone(r['resolved_language']);self.assertFalse(r['segments'])

    def test_wiki_partial_scope_cannot_turn_truncated_foreign_token_into_english(self):
        # Include a second visible foreign token so the chunk still requires a partial scope.
        p,c=self.wiki_row('Wheat uses ЖLongMixedScriptToken in a name with Травополье. Irrigation affects crop yield.')
        start=c['text'].index('LongMixed');c['char_start']=start;c['text']=c['text'][start:]
        r=reconcile(p,c)
        self.assertEqual(r['excluded_non_latin_tokens'][0]['surface'],'LongMixedScriptToken')

    def test_changed_scoped_marker_replay_is_rejected(self):
        from raed_agritrust.scoped_fields import annotate_scopes
        p,c=self.wiki_row('Wheat irrigation uses Травополье in an original name. Crop yield varies.[参考16]')
        r=reconcile(p,c);r['text_sha256']=text_hash(c['text']);r['segments'][-1]['working_text_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'marker replay differs'):annotate_scopes(c,r)
