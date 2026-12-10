"""Failure-driven tests for task-spec R1 admission evidence."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from raed_agritrust import r1_auto_qualification as q

ROOT = Path(__file__).resolve().parents[1]
REQUIRES_PROCESSED = unittest.skipUnless(
    (ROOT / 'data/processed').is_dir(),
    'local processed releases are not checked into the repository',
)
PURPOSES = ('download', 'index', 'train', 'distill', 'redistribute', 'external_teacher')
TEXT = ('Maize yield responded to split nitrogen application under rainfed conditions. '
        'The trial used four replicates and measured grain moisture at harvest.')
REF = 'p' * 64


def baseline():
    row = dict(chunk_id='a' * 64, text=TEXT, text_sha256=q.text_hash(TEXT),
               char_start=0, char_end=len(TEXT), doc_version=q.text_hash(TEXT),
               source_hash='s' * 64, source_id='test-source', source_family='f' * 64,
               split='train', language='en', rights_decision_ref=REF,
               upstream_locator=dict(path='data/raw/example.xml'),
               record_id='r' * 64, position=dict(paragraph=0), snapshot_id='snap',
               chunker_version='agris-abstract-sentence-boundaries-v1',
               license='CC-BY-4.0', doc_id='d' * 64,
               consolidation_source_run='test-cohort', license_scope='test')
    parent = dict(content=dict(text=TEXT), source_hash='s' * 64)
    permission = dict(decision_ref=REF, purposes={p: dict(eligible=True) for p in PURPOSES})
    source = dict(valid_from='2020-01-01', valid_until='2030-01-01')
    return row, parent, permission, source


_UNSET = object()


def decide(changes=None, parent=None, permission=_UNSET, source=_UNSET,
           reserved=None, topic_ids=None, linked=None, rights=None):
    row, p0, perm0, src0 = baseline()
    row.update(changes or {})
    parent = p0 if parent is None else parent
    permission = perm0 if permission is _UNSET else permission
    source = src0 if source is _UNSET else source
    with patch('raed_agritrust.knowledge_quality.sources.validate_record', return_value=[]):
        return q.evaluate(row, permission, source, reserved or set(),
                          topic_ids or set(), linked or set(), rights or {},
                          parent, '2026-11-05', 30)


class RuleTests(unittest.TestCase):
    def test_clean_row_is_admitted_with_all_rules_passing(self):
        d = decide(None, None)
        self.assertEqual(d['state'], 'qualified', d['reasons'])
        self.assertTrue(all(d['rule_flags'].values()))
        self.assertEqual(d['purposes']['index'], 'yes')

    def test_changed_chunk_text_is_rejected(self):
        d = decide(dict(text_sha256='0' * 64), None)
        self.assertIn('rule_fail:chunk_text_hash', d['reasons'])
        self.assertEqual(d['state'], 'excluded')

    def test_parent_span_mismatch_is_rejected(self):
        corrupted = 'X' * 10 + TEXT[10:]
        d = decide(None, dict(content=dict(text=corrupted), source_hash='s' * 64))
        self.assertFalse(d['rule_flags']['parent_span_faithful'])
        self.assertIn('rule_fail:parent_span_faithful', d['reasons'])

    def test_parent_version_mismatch_is_rejected(self):
        d = decide(dict(doc_version='0' * 64), None)
        self.assertFalse(d['rule_flags']['parent_version'])
        self.assertIn('rule_fail:parent_version', d['reasons'])

    def test_missing_metadata_is_rejected(self):
        d = decide(dict(chunker_version=''), None)
        self.assertFalse(d['rule_flags']['metadata_complete'])
        self.assertIn('rule_fail:metadata_complete', d['reasons'])

    def test_missing_provenance_is_rejected(self):
        d = decide(dict(upstream_locator={}), None)
        self.assertIn('original_provenance_missing', d['reasons'])

    def test_short_fragment_is_rejected(self):
        d = decide(dict(text='too short', text_sha256=q.text_hash('too short'),
                        char_end=9, doc_version=q.text_hash('too short')),
                   dict(content=dict(text='too short'), source_hash='s' * 64))
        self.assertIn('insufficient_standalone_information', d['reasons'])

    def test_unresolved_permission_is_rejected(self):
        d = decide(None, None, permission=None, source=None)
        self.assertIn('effective_source_permission_unresolved', d['reasons'])
        self.assertFalse(d['rule_flags']['source_permission'])

    def test_index_permission_denial_is_rejected(self):
        row, parent, permission, source = baseline()
        permission = copy.deepcopy(permission)
        permission['purposes']['index']['eligible'] = False
        d = decide(None, None, permission=permission, source=source)
        self.assertIn('index_permission_not_granted', d['reasons'])

    def test_evaluation_reserved_family_is_isolated(self):
        d = decide(None, None, reserved={'f' * 64})
        self.assertIn('evaluation_reserved_family', d['reasons'])

    def test_topic_scope_mask_propagates(self):
        d = decide(None, None, topic_ids={'a' * 64})
        self.assertIn('topic_scope_quarantine', d['reasons'])

    def test_lexical_duplicate_is_linked_not_counted(self):
        d = decide(None, None, linked={'a' * 64})
        self.assertIn('lexical_duplicate_linked', d['reasons'])
        self.assertEqual(d['state'], 'excluded')

    def test_disagreeing_rights_ledger_is_rejected(self):
        d = decide(None, None, rights={'test-source': {'index': dict(eligible=False)}})
        self.assertIn('rights_ledger_disagrees:index', d['reasons'])

    @REQUIRES_PROCESSED
    def test_no_row_claims_expert_or_internal_protocol_qualification(self):
        d = decide(None, None)
        self.assertNotIn('expert_verified', d)
        self.assertNotIn('internal_protocol_qualified', d)
        rules = json.loads((ROOT / 'data/processed/r1-auto-qualification'
                            / 'r1-auto-qualification-smoke-20261105-02'
                            / 'quality-rules.json').read_text())
        self.assertFalse(rules['human_review_performed'])
        self.assertFalse(rules['expert_verified'])
        self.assertEqual(rules['internal_protocol_qualified'], 0)
        self.assertEqual(rules['semantic_recall'], 'not_measured')

    @REQUIRES_PROCESSED
    def test_strict_readiness_gate_is_untouched(self):
        report = json.loads((ROOT / 'data/processed/data-readiness'
                            / 'data-readiness-20261105-02' / 'report.json').read_text())
        self.assertFalse(report['formal_data_completion'])
        self.assertEqual(report['R1']['qualified'], 0)
        source = (ROOT / 'src/raed_agritrust/knowledge_quality.py').read_text()
        self.assertIn("if review is None: return ['semantic_quality_not_reviewed']", source)

    def test_config_contract_matches_frozen_bindings(self):
        cfg = json.loads((ROOT / 'configs/data/r1-auto-qualification-20261105-01.json').read_text())
        self.assertEqual(cfg['schema_version'], q.VERSION)
        self.assertEqual(set(q.INPUT_KEYS), set(k for k in cfg if k in q.INPUT_KEYS))
        self.assertEqual(set(q.POINTER_FILES), set(cfg['pointers']))
        self.assertEqual(cfg['target'], 1000000)
        self.assertFalse(cfg['formal_R1_acceptance'])

    @REQUIRES_PROCESSED
    def test_partial_scan_is_never_activatable(self):
        report = json.loads((ROOT / 'data/processed/r1-auto-qualification'
                            / 'r1-auto-qualification-smoke-20261105-02'
                            / 'report.json').read_text())
        self.assertFalse(report['full_scan'])
        source = (ROOT / 'src/raed_agritrust/r1_auto_qualification.py').read_text()
        self.assertIn('partial scan cannot be activated', source)
        self.assertIn("if report['full_scan']:", source)


class StructuralGuardTests(unittest.TestCase):
    """Regression for the real full-scan failure: some cohorts lack license/chunker metadata."""

    def test_missing_structural_field_fails_closed_without_exception(self):
        d = q.guarded_decision(['text_sha256', 'record_id'])
        self.assertEqual(d['state'], 'excluded')
        self.assertIn('row_field_missing:text_sha256', d['reasons'])
        self.assertIn('rule_fail:metadata_complete', d['reasons'])
        self.assertFalse(d['rule_flags']['metadata_complete'])
        self.assertEqual(set(d['purposes'].values()), {'unknown'})

    def test_guard_rule_flags_match_normal_decision_shape(self):
        d = q.guarded_decision(['text'])
        normal = decide(None, None)
        self.assertEqual(set(d['rule_flags']), set(normal['rule_flags']) - {'exact_duplicate_free'}
                         | {'exact_duplicate_free'})
        self.assertEqual(set(d['purposes']), set(normal['purposes']))

    def test_absent_license_and_chunker_version_are_not_hard_key_errors(self):
        row, parent, permission, source = baseline()
        for key in ('license', 'chunker_version'):
            row.pop(key)
        with patch('raed_agritrust.knowledge_quality.sources.validate_record', return_value=[]):
            d = q.evaluate(row, permission, source, set(), set(), set(), {},
                           parent, '2026-11-05', 30)
        self.assertFalse(d['rule_flags']['metadata_complete'])
        self.assertEqual(d['state'], 'excluded')
        evidence = dict(license=row.get('license'), chunker_version=row.get('chunker_version'))
        self.assertEqual(evidence, dict(license=None, chunker_version=None))

    @REQUIRES_PROCESSED
    def test_exact_duplicate_rule_is_listed_once(self):
        rules = json.loads((ROOT / 'data/processed/r1-auto-qualification'
                            / 'r1-auto-qualification-smoke-20261105-03'
                            / 'quality-rules.json').read_text())
        self.assertEqual(len(rules['rule_names']), len(set(rules['rule_names'])))
        self.assertIn('exact_duplicate_free', rules['rule_names'])


if __name__ == '__main__':
    unittest.main()
