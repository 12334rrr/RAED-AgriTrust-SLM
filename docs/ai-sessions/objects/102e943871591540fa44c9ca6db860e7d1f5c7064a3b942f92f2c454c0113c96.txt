"""Inline powers must not silently turn into ordinary integer digits."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from raed_agritrust.paragraph_markup_scope import inspect_node,scan
from raed_agritrust.paragraph_cpt import open_state
from raed_agritrust.data_pipeline.contract import normalize,text_hash
from raed_agritrust.data_pipeline.store import Store


class ParagraphMarkupTests(unittest.TestCase):
    def test_numeric_power_and_unicode_power_are_quarantined_without_rewriting(self):
        node=ET.fromstring('<p>The reported expression is 6.10 × 10<sup>4</sup> in the article.</p>')
        self.assertIn('104',normalize(''.join(node.itertext())))
        self.assertIn('numeric_base_superscript_flattening',inspect_node(node)['reasons'])
        self.assertIn('numeric_unicode_superscript_flattening',inspect_node(ET.fromstring('<p>The coefficient is 10⁴.</p>'))['reasons'])

    def test_citations_chemical_subscripts_and_isotope_prefixes_are_distinct(self):
        for xml in ('<p>The value 2<sup><xref rid="b1">3</xref></sup> cites a paper.</p>','<p>Water is H<sub>2</sub>O in this source.</p>','<p><sup>15</sup>N was used as an isotope tracer.</p>'):
            self.assertEqual(inspect_node(ET.fromstring(xml))['reasons'],[])

    def test_rich_formula_requires_a_validated_renderer(self):
        node=ET.fromstring('<p>An expression <inline-formula><tex-math>a^2+b^2=c^2</tex-math></inline-formula> is present.</p>')
        self.assertIn('unvalidated_rich_math_flattening',inspect_node(node)['reasons'])

    def test_actual_source_xpath_and_hash_are_replayed(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();source=root/'source';source.mkdir();raw=root/'article.xml'
            raw.write_text('<article><front><article-meta><article-id pub-id-type="pmc">1</article-id></article-meta></front><body><p>A coefficient of 10<sup>4</sup> is reported for this fixture.</p><p>Wheat plants were grown in the specified field.</p></body></article>')
            tree=ET.parse(raw).getroot();sha=hashlib.sha256(raw.read_bytes()).hexdigest();db=open_state(source/'corpus.sqlite')
            for i,node in enumerate(tree.findall('./body/p'),1):
                text=normalize(''.join(node.itertext()));r=dict(chunk_id=str(i),text=text,text_sha256=text_hash(text),source_hash=sha,upstream_locator=dict(path='article.xml'),position=dict(xpath=f'/article/body/p[{i}]'))
                db.execute('INSERT INTO rows(cid,pkey,source_key,payload)VALUES(?,?,?,?)',(str(i),'parent','source',Store.pack(r)))
            db.commit();db.close();result=scan(root,source)
            self.assertEqual(result['report']['source_paragraphs_scanned'],2);self.assertEqual(len(result['evidence']),1);self.assertEqual(result['evidence'][0]['chunk_id'],'1')
            raw.write_text(raw.read_text().replace('10<sup>4','10<sup>5'))
            with self.assertRaises(ValueError):scan(root,source)


if __name__=='__main__':unittest.main()
