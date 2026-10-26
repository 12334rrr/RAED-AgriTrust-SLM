"""Restrictions at the package, individual record and abstract span boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from raed_agritrust.auto_release.agris_metadata import abstract_codes, release, package_evidence, frozen_corpora
from raed_agritrust.data_pipeline.contract import normalize, file_hash, digest

RULES = json.loads((Path(__file__).resolve().parents[1] / 'configs/acquisition/global-expansion-20261024/agris-metadata-release.json').read_text())['rules']


def example():
    abstract = ('The wheat crop was grown in soil with irrigation and the yield was measured for the study. '
                'These results are evidence from the research field and are relevant to agricultural production. '
                'The reported observations describe the local conditions and do not establish a universal recommendation.')
    title = 'Wheat irrigation field study'
    header = dict(license=['CC-BY-4.0', 'https://creativecommons.org/licenses/by/4.0/'],
                  rights=['This dataset can be freely downloaded, and metadata in this dataset can be freely reused.'])
    row = dict(record_type='document', source_hash='a' * 64, upstream_locator=dict(path='data/raw/test.xml', type='agris'),
               metadata=dict(dataset_header=header, license_declarations=header['license'][:],
                             abstracts=[dict(text=abstract, lang='en')], titles=[dict(text=title, lang='en')],
                             language='en', evidence_class='research_abstract'),
               content=dict(text=normalize(title + '\n\n' + abstract)))
    return row, dict(char_start=0, char_end=len(row['content']['text'])), {'data/raw/test.xml': {'sha256': 'a' * 64}}


class AgrisMetadataReleaseTests(unittest.TestCase):
    def test_package_permission_cannot_override_a_record_exception(self):
        row, chunk, packages = example()
        self.assertEqual(abstract_codes(row, chunk, packages, RULES), [])
        for declaration in ['All rights reserved', 'CC-BY-NC-4.0', 'unknown', 'CC-BY-3.0']:
            other = deepcopy(row)
            other['metadata']['license_declarations'].insert(0, declaration)
            self.assertIn('record_rights_exception_or_unknown', abstract_codes(other, chunk, packages, RULES))
        packages['data/raw/test.xml']['sha256'] = 'b' * 64
        self.assertIn('package_version_not_reviewed', abstract_codes(row, chunk, packages, RULES))

    def test_title_only_chunks_and_bibliographic_records_do_not_become_knowledge(self):
        row, chunk, packages = example()
        chunk['char_end'] = len(row['metadata']['titles'][0]['text'])
        self.assertIn('chunk_has_insufficient_abstract_context', abstract_codes(row, chunk, packages, RULES))
        row['record_type'] = 'metadata'
        self.assertIn('bibliographic_metadata_not_knowledge', abstract_codes(row, chunk, packages, RULES))

    def test_unmapped_abstract_and_untested_language_are_quarantined(self):
        row, chunk, packages = example()
        row['content']['text'] += ' fabricated extra text'
        self.assertIn('abstract_field_mapping_mismatch', abstract_codes(row, chunk, packages, RULES))
        row, chunk, packages = example()
        row['metadata']['language'] = 'fr'
        self.assertIn('substantive_supported_abstract_not_demonstrated', abstract_codes(row, chunk, packages, RULES))

    def test_pesticide_plural_cannot_evade_baseline_singular_signal(self):
        row, chunk, packages = example()
        row['metadata']['abstracts'][0]['text'] += ' Several pesticides were sprayed in the trial.'
        row['content']['text'] = row['metadata']['titles'][0]['text'] + '\n\n' + row['metadata']['abstracts'][0]['text']
        chunk['char_end'] = len(row['content']['text'])
        self.assertIn('pesticide_or_application_context_not_approved', abstract_codes(row, chunk, packages, RULES))

    def test_one_supported_abstract_does_not_validate_an_untagged_foreign_field(self):
        row, chunk, packages = example()
        foreign = 'Исследование сельского хозяйства и урожая в условиях орошения. ' * 6
        row['metadata']['abstracts'].append(dict(text=foreign, lang=None))
        row['content']['text'] += '\n\n' + foreign.strip()
        chunk['char_end'] = len(row['content']['text'])
        self.assertIn('chunk_contains_unvalidated_abstract_field', abstract_codes(row, chunk, packages, RULES))

    def test_completed_marker_required_before_any_release_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / 'cfg.json'
            cfg.write_text(json.dumps(dict(schema_version='agris-metadata-index-release-v1', index_shards=1)))
            with self.assertRaisesRegex(ValueError, 'complete normalization'):
                release(root, 'base-one', 'output-one', cfg)
            self.assertFalse((root / 'data/processed/acquisition-release/output-one').exists())

    def test_package_evidence_refuses_modified_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / 'data/raw/test.xml'; raw.parent.mkdir(parents=True); raw.write_text('original')
            binding = dict(path='data/raw/test.xml', sha256=file_hash(raw), bytes=raw.stat().st_size)
            audit = dict(binding, ccby4_metadata_header=True, root='{http://purl.org/dc/dcmitype/}Dataset',
                         header={'{http://purl.org/dc/elements/1.1/}license': ['CC-BY-4.0'],
                                 '{http://purl.org/dc/terms/}license': ['https://creativecommons.org/licenses/by/4.0/'],
                                 '{http://purl.org/dc/terms/}rights': ['Metadata in this dataset can be freely reused.']})
            cached = root / 'audit.json'; cached.write_text(json.dumps([audit]))
            sources = []
            for name, url in [('agris_ods_page', 'https://www.fao.org/agris/agris-ods'),
                              ('agris_ccby4_announcement', 'https://aims.fao.org/index.php/news/fao-releases-agris-open-data-set-enhance-global-access-agricultural-knowledge')]:
                snapshot = root / ('data/interim/global-normalization-20261025-01/_' + name + '.response')
                snapshot.parent.mkdir(parents=True, exist_ok=True)
                snapshot.write_text('Synthetic fixture: metadata CC BY 4.0')
                sources.append(dict(id=name, url=url, sha256=file_hash(snapshot)))
            evidence = root / 'evidence.json'; evidence.write_text(json.dumps(dict(
                header_audit_ref='audit.json', header_audit_sha256=file_hash(cached), source_bindings=[binding], source_evidence=sources)))
            self.assertEqual(set(package_evidence(root, evidence, [binding['path']])), {binding['path']})
            raw.write_text('modified')
            with self.assertRaisesRegex(ValueError, 'differ'):
                package_evidence(root, evidence, [binding['path']])

    def test_frozen_corpora_preserve_split_constraints_and_detect_changed_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); corpus = root / 'previous.jsonl'
            corpus.write_text(json.dumps(dict(text='Wheat irrigation evidence.', source_family='work-one', split='test')) + '\n')
            ref = dict(path='previous.jsonl', sha256=file_hash(corpus))
            texts, families, report = frozen_corpora(root, [ref])
            self.assertIn(digest(normalize('Wheat irrigation evidence.')), texts)
            self.assertEqual(families, {'work-one': {'test'}})
            self.assertEqual(report[0]['rows'], 1)
            corpus.write_text('changed')
            with self.assertRaisesRegex(ValueError, 'changed'):
                frozen_corpora(root, [ref])
