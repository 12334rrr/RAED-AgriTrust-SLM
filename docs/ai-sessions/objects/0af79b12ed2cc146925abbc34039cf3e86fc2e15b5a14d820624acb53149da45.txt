import unittest,json,tempfile
from pathlib import Path
from scripts.build_hse_acquisition_plan import frozen_display
from scripts.build_hse_evidence import notice_identity
from raed_agritrust.data_completion import binding,dump
from raed_agritrust.hse_register import Document,parse_product,product_links,official_link

BASE='https://secure.pesticides.gov.uk/pestreg/getfullproduct.asp?productid=123&pageno=1&origin=prodsearch'

def fixture(expiry='09/09/2099',territory='Great Britain only',mapp='12345',extra=''):
    rows=[('Product Name:','Fixture crop product'),('MAPP (Reg.) Number:',mapp),('Extent of Authorisation:',territory),('Active Substance(s):','750.000 g / l fixture ingredient'),('Formulation Type:','Soluble concentrate'),('Crops:','wheat (winter, seed), barley'),('Product Expiry Date <a href="#notes">(notes)</a>:',expiry),('Available Notices:','<a href="getfile.asp?documentid=12&amp;approvalno=20260001">20260001</a> (Withdrawal)')]
    return ('<html><head><meta charset="utf-8"></head><body><h1>Fixture crop product ('+mapp+') - Authorisation Details</h1><table>'+''.join('<tr><td>'+a+'</td><td>'+b+'</td></tr>'for a,b in rows)+extra+'</table></body></html>').encode()


class HseRegisterTests(unittest.TestCase):
    def test_exact_original_html_coordinates_preserve_units_conditions_and_unknowns(self):
        data=fixture();r=parse_product(data,BASE);source=data.decode()
        for evidence in r['fields'].values():
            for value in (evidence,evidence['label_evidence']):self.assertEqual(source[slice(*value['source_span'])],value['raw_surface'])
        self.assertEqual(r['fields']['crops']['value'],'wheat (winter, seed), barley')
        self.assertIn('750.000 g / l',r['fields']['active_substances']['value'])
        self.assertIsNone(r['field_application_dose']);self.assertIsNone(r['phi_days']);self.assertFalse(r['complete_label']);self.assertFalse(r['formal_R4'])

    def test_placeholder_dates_and_gb_ni_never_become_current_use_permission(self):
        gb=parse_product(fixture(),BASE);ni=parse_product(fixture(territory='Northern Ireland only'),BASE)
        self.assertEqual(gb['listed_expiry_state'],'extension_placeholder_not_terminal_date')
        self.assertEqual(gb['current_authorisation_status'],'not_established')
        self.assertNotEqual(gb['fields']['territory']['value'],ni['fields']['territory']['value'])
        self.assertEqual(gb['source_family'],ni['source_family']);self.assertNotEqual(gb['source_sha256'],ni['source_sha256'])
        dated=parse_product(fixture(expiry='31/12/2029'),BASE);self.assertEqual(dated['current_authorisation_status'],'not_established')

    def test_changed_identity_duplicate_labels_and_merged_cells_fail(self):
        values=[fixture(extra='<tr><td>MAPP (Reg.) Number:</td><td>67890</td></tr>'),fixture().replace(b'<td>12345</td>',b'<td>67890</td>'),fixture().replace(b'<td>12345</td>',b'<td rowspan="2">12345</td>')]
        for data in values:
            with self.subTest(data=data),self.assertRaises(ValueError):parse_product(data,BASE)

    def test_encoding_and_coordinates_do_not_use_normalized_or_replacement_text(self):
        source='<html><head><meta charset="iso-8859-1"></head><body><p>caf\xe9 &amp; ２０</p></body></html>'
        source=source.replace('２０','20');data=source.encode('iso-8859-1');doc=Document(data);node=next(doc.root.descendants('p'));e=doc.evidence(node)
        self.assertEqual(e['value'],'café & 20');self.assertEqual(source[slice(*e['source_span'])],'café &amp; 20')
        with self.assertRaises(ValueError):Document(b'<meta charset="utf-8">\xff')
        with self.assertRaises(ValueError):Document(b'<meta charset="utf-8"><meta charset="iso-8859-1">')

    def test_non_table_markup_warning_is_not_permission_to_repair_broken_fields(self):
        data=fixture().replace(b'</body>',b'<p><a href="#top">Back to Top</p></a></body>');r=parse_product(data,BASE);self.assertTrue(r['non_table_structure_warnings'])
        with self.assertRaises(ValueError):Document(fixture().replace(b'<td>12345</td>',b'<td><p>12345</td></p>'))

    def test_public_link_allowlist_rejects_external_duplicate_parameters_and_script(self):
        href='getfile.asp?documentid=12&approvalno=20260001';self.assertTrue(official_link(BASE,href,'notice').startswith('https://secure.pesticides.gov.uk/'))
        for bad in ('https://evil.example/pestreg/getfile.asp?documentid=12&approvalno=20260001','javascript:alert(1)','getfile.asp?documentid=12&documentid=13&approvalno=20260001','getfile.asp?documentid=12&approvalno=not-a-date','getfile.asp?documentid=12&approvalno=20260001#x'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):official_link(BASE,bad,'notice')
        data=b'<html><body><script>var x="<a href=\'getfullproduct.asp?productid=99\'>fake</a>";</script><a href="getfullproduct.asp?productid=12">real</a></body></html>'
        self.assertEqual(len(product_links(data,BASE)),1)

    def test_name_family_groups_versions_without_merging_their_source_rows(self):
        one=parse_product(fixture(mapp='12345'),BASE);two=parse_product(fixture(mapp='54321'),BASE)
        self.assertEqual(one['source_family'],two['source_family']);self.assertNotEqual(one['mapp_number'],two['mapp_number']);self.assertNotEqual(one['source_sha256'],two['source_sha256'])

    def test_cached_assets_keep_their_original_registered_display_metadata(self):
        with tempfile.TemporaryDirectory()as td:
            root=Path(td).resolve();raw=root/'data/raw/external/hse/cached.html';raw.parent.mkdir(parents=True);raw.write_bytes(fixture())
            entry=dict(binding(root,raw),dataset='Original frozen review name',adapter='html',source_id='hse-public-pesticide-evidence')
            manifest=root/'data/manifests/dashboard-raw-extensions.json';manifest.parent.mkdir(parents=True);dump(manifest,dict(files=[entry]))
            found,ref=frozen_display(root,raw);self.assertEqual(found['dataset'],'Original frozen review name');self.assertEqual(ref,binding(root,raw))
            raw.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'differs'):frozen_display(root,raw)

    def test_foreign_or_ambiguous_cached_registration_is_rejected(self):
        with tempfile.TemporaryDirectory()as td:
            root=Path(td).resolve();raw=root/'data/raw/external/hse/cached.html';raw.parent.mkdir(parents=True);raw.write_bytes(fixture());m=root/'data/manifests/dashboard-raw-extensions.json';m.parent.mkdir(parents=True)
            entry=dict(binding(root,raw),dataset='Fixture',adapter='html',source_id='foreign')
            dump(m,dict(files=[entry]))
            with self.assertRaisesRegex(ValueError,'scope differs'):frozen_display(root,raw)
            entry['source_id']='hse-public-pesticide-evidence';dump(m,dict(files=[entry,entry]))
            with self.assertRaisesRegex(ValueError,'unique'):frozen_display(root,raw)

    def test_notice_identity_includes_the_authorisation_number(self):
        a=dict(document_id='12',notice_number='20260001');b=dict(document_id='12',notice_number='20260002')
        self.assertNotEqual(notice_identity(a),notice_identity(b))

if __name__=='__main__':unittest.main()
