"""Failure-driven tests for the complete expert-review package.

The regression targets are: a stable per-row schema, an item signature that
binds every machine-side field but never the (empty) expert block, a fail-closed
active pointer, and an import path that refuses invented reviewer identities.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from raed_agritrust import expert_review_package as p
from raed_agritrust.data_completion import binding, dump


class SchemaTests(unittest.TestCase):
    def test_template_key_set_is_stable(self):
        item = p.template_item()
        self.assertEqual(set(item), p.EXPECTED_KEYS)
        self.assertEqual(item['schema_version'], p.VERSION)
        self.assertEqual(item['review_status'], 'pending_expert_review')

    def test_expert_block_is_entirely_unfilled(self):
        review = p.template_item()['expert_review']
        self.assertEqual(set(review['criteria']), set(p.CRITERIA))
        for value in review['criteria'].values():
            self.assertIsNone(value['decision'])
            self.assertIsNone(value['basis'])
            self.assertEqual(value['evidence_spans'], [])
        self.assertEqual(set(review['dose_fields']), set(p.DOSE_FIELDS))
        for key in ('reviewer_id', 'decision', 'reviewed_at',
                    'agricultural_fact_accuracy', 'reviewer_signature'):
            self.assertIsNone(review[key])

    def test_no_acceptance_flags_are_set(self):
        flags = p.template_item()['status_flags']
        for key in ('human_review_performed', 'expert_verified',
                    'formal_R1_qualified', 'formal_R1_acceptance',
                    'teacher_distillation', 'external_data_egress'):
            self.assertFalse(flags[key])
        self.assertIn('still exits 2', flags['strict_readiness_gate'])

    def test_agricultural_fields_are_null_not_invented(self):
        ctx = p.template_item()['agricultural_context']
        for key in ('crop', 'region', 'growth_stage', 'validity',
                    'applicable_conditions'):
            self.assertIsNone(ctx[key])

    def test_item_signature_is_deterministic(self):
        item = p.template_item()
        item['text'] = 'a real agricultural fragment'
        item['item_sha256'] = p.item_signature(item)
        self.assertEqual(p.item_signature(item), item['item_sha256'])

    def test_signature_changes_when_provenance_changes(self):
        item = p.template_item()
        item['text'] = 'same text'
        before = p.item_signature(item)
        item['source_hash'] = 'f' * 64
        self.assertNotEqual(p.item_signature(item), before)

    def test_expert_block_is_excluded_from_signature(self):
        item = p.template_item()
        item['text'] = 'same text'
        before = p.item_signature(item)
        item['expert_review']['decision'] = 'accept'
        self.assertEqual(p.item_signature(item), before)

    def test_decision_schema_covers_all_eight_criteria(self):
        schema = p._decision_schema()
        self.assertEqual(set(schema['properties']['criteria']['required']),
                         set(p.CRITERIA))
        self.assertEqual(set(schema['properties']['dose_fields']['properties']),
                         set(p.DOSE_FIELDS))
        self.assertIn('reviewer_authorization_evidence', schema['required'])

    def test_sheet_columns_are_unique_and_complete(self):
        self.assertEqual(len(p.SHEET_COLUMNS), len(set(p.SHEET_COLUMNS)))
        for column in ('review_item_id', 'item_sha256', 'chunk_id',
                       'reviewer_id', 'decision'):
            self.assertIn(column, p.SHEET_COLUMNS)
        for name in p.CRITERIA:
            self.assertIn('criterion_' + name + '_decision', p.SHEET_COLUMNS)

    def test_all_six_purposes_default_to_unknown(self):
        item = p.template_item()
        self.assertEqual(set(item['machine_screening']['purposes']), set(p.PURPOSES))
        self.assertTrue(all(v == 'unknown'
                            for v in item['machine_screening']['purposes'].values()))


class PointerGuardTests(unittest.TestCase):
    def fixture(self, root):
        (root / 'data/manifests').mkdir(parents=True)
        (root / 'data/processed/review').mkdir(parents=True)
        manifest = root / 'data/processed/review/manifest.json'
        dump(manifest, {'schema_version': p.VERSION, 'full_scan': True})
        ref = binding(root, manifest)
        dump(root / 'data/manifests' / p.POINTER,
             dict(schema_version=p.SCHEMA, manifest=ref))
        return ref

    def test_valid_pointer_returns_bound_reference(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            self.assertEqual(p.checked_ref(root), ref)

    def test_tampered_sha256_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            dump(root / 'data/manifests' / p.POINTER,
                 dict(schema_version=p.SCHEMA,
                      manifest=dict(ref, sha256='0' * 64)))
            with self.assertRaises(ValueError):
                p.checked_ref(root)

    def test_tampered_bytes_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            dump(root / 'data/manifests' / p.POINTER,
                 dict(schema_version=p.SCHEMA,
                      manifest=dict(ref, bytes=ref['bytes'] + 1)))
            with self.assertRaises(ValueError):
                p.checked_ref(root)

    def test_wrong_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ref = self.fixture(root)
            dump(root / 'data/manifests' / p.POINTER,
                 dict(schema_version='other', manifest=ref))
            with self.assertRaises(ValueError):
                p.checked_ref(root)

    def test_missing_pointer_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                p.checked_ref(Path(d))

    def test_malformed_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.fixture(root)
            dump(root / 'data/manifests' / p.POINTER,
                 dict(schema_version=p.SCHEMA, manifest={'path': 'x'}))
            with self.assertRaises(ValueError):
                p.checked_ref(root)

    def test_stat_guard_detects_changed_size(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            target = root / 'artifact.bin'
            target.write_bytes(b'abc')
            ref = binding(root, target)
            p._stat_verify(root, ref)
            ref['bytes'] += 1
            with self.assertRaises(ValueError):
                p._stat_verify(root, ref)


class ImportGuardTests(unittest.TestCase):
    def test_empty_roster_rejects_every_submitted_decision(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            decisions = root / 'decisions.jsonl'
            out = root / 'import-report.json'
            item = p.template_item()
            item['review_item_id'] = 'a' * 64
            item['chunk_id'] = 'b' * 64
            item['item_sha256'] = 'c' * 64
            decision = dict(
                review_item_id='a' * 64, item_sha256='c' * 64, chunk_id='b' * 64,
                reviewer_id='invented-person', reviewer_role='domain_expert',
                reviewer_authorization_evidence='none',
                reviewed_at='2026-11-06T10:00:00Z', decision='accept',
                criteria={n: dict(decision='pass', basis='looked fine',
                                  evidence_spans=[]) for n in p.CRITERIA})
            decisions.write_text(json.dumps(decision) + '\n', encoding='utf-8')

            class FakeDb:
                def execute(self, sql, args):
                    class Cur:
                        def fetchone(inner):
                            return {'chunk_id': 'b' * 64, 'item_sha256': 'c' * 64}
                    return Cur()

            class FakePackage:
                view = 'v' * 64
                m = {'run_id': 'test-run'}
                db = FakeDb()

                def close(self):
                    pass

            with patch.object(p, 'Package', return_value=FakePackage()):
                report = p.import_decisions(root, decisions, out,
                                            roster=str(root / 'missing-roster.json'))
            self.assertEqual(report['read'], 1)
            self.assertEqual(report['accepted'], 0)
            self.assertEqual(report['rejected'], 1)
            self.assertEqual(report['roster_people'], 0)
            self.assertEqual(report['rejection_reasons'],
                             {'reviewer_not_in_accountable_roster': 1})
            self.assertFalse(report['human_review_performed'])
            self.assertFalse(report['formal_R1_acceptance'])
            self.assertEqual(report['formal_R1_qualified'], 0)
            self.assertTrue(out.is_file())

    def test_mismatched_item_signature_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            decisions = root / 'decisions.jsonl'
            out = root / 'import-report.json'
            bad = dict(review_item_id='a' * 64, item_sha256='0' * 64,
                       chunk_id='b' * 64, decision='accept',
                       reviewer_id='x', reviewer_role='domain_expert',
                       reviewer_authorization_evidence='x',
                       reviewed_at='2026-11-06T10:00:00Z', criteria={})
            decisions.write_text(json.dumps(bad) + '\n', encoding='utf-8')

            class FakeDb:
                def execute(self, sql, args):
                    class Cur:
                        def fetchone(inner):
                            return None
                    return Cur()

            class FakePackage:
                view = 'v' * 64
                m = {'run_id': 'test-run'}
                db = FakeDb()

                def close(self):
                    pass

            with patch.object(p, 'Package', return_value=FakePackage()):
                report = p.import_decisions(root, decisions, out,
                                            roster=str(root / 'missing-roster.json'))
            self.assertEqual(report['rejection_reasons'],
                             {'item_signature_mismatch': 1})
            self.assertEqual(report['accepted'], 0)


if __name__ == '__main__':
    unittest.main()
