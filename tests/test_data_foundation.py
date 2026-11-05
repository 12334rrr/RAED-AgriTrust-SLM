"""Failure-driven tests for the per-purpose foundation decision contract."""
import json
from pathlib import Path
import tempfile
import unittest

from raed_agritrust import data_foundation as df


def source(eligible):
    return {'source_id': 'src', 'purposes': {p: {'eligible': eligible} for p in df.PURPOSES}}


def row(cid='a' * 64, family='f' * 64, status='pending_semantic_validation', reasons=None):
    return dict(cid=cid, pkey='p' * 64, cohort='cohort', source_id='src', family=family,
                split='train', text_sha='t' * 64, row_sha='r' * 64, permission_ref='perm',
                status=status, reasons=json.dumps(reasons or []), safety='[]', language='{}',
                review_ref=None)


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.rights = {'src': source(True)}

    def decide(self, **kwargs):
        return df.decide(row(**kwargs), self.rights, set(), {}, set())

    def test_every_record_denies_formal_acceptance(self):
        r = self.decide()
        for key in ('formal_R1_qualified', 'human_review_performed', 'expert_verified',
                    'teacher_distillation'):
            self.assertIs(r[key], False)
        self.assertIn('structured_rule_checked', r['evidence_basis'])
        self.assertEqual(len(r['record_sha256']), 64)

    def test_pending_semantic_validation_does_not_inherit_train_rights(self):
        # Source-level train/distill/egress eligibility is real, but the chunk
        # itself has no semantic review evidence: row-level use stays unknown.
        r = self.decide()
        self.assertEqual(r['terminal_state'], 'accepted_auto')
        self.assertEqual(r['purposes']['download'], 'yes')
        self.assertEqual(r['purposes']['index'], 'yes')
        for p in ('train', 'distill', 'redistribute', 'external_teacher'):
            self.assertEqual(r['purposes'][p], 'unknown')

    def test_missing_source_decision_keeps_every_purpose_unknown(self):
        r = df.decide(row(), {}, set(), {}, set())
        self.assertTrue(all(v == 'unknown' for v in r['purposes'].values()))
        self.assertIn('unresolved', r['evidence_basis'])

    def test_topic_mask_is_hard_quarantine_with_explicit_reason(self):
        cid = 'b' * 64
        r = df.decide(row(cid=cid), self.rights, {cid}, {}, set())
        self.assertEqual(r['terminal_state'], 'quarantine')
        self.assertIn('topic_subject_scope_quarantine', r['reasons'])
        self.assertTrue(r['topic_scope_quarantined'])
        self.assertTrue(all(v == 'unknown' for v in r['purposes'].values()))

    def test_reserved_evaluation_family_is_isolated(self):
        family = '9' * 64
        r = df.decide(row(family=family), self.rights, set(), {}, {family})
        self.assertEqual(r['terminal_state'], 'quarantine')
        self.assertIn('evaluation_source_family_reserved', r['reasons'])
        self.assertTrue(r['evaluation_reserved_family'])

    def test_review_pending_reason_is_not_silently_accepted(self):
        r = self.decide(status='pending_semantic_validation',
                        reasons=['language_review_pending'])
        self.assertEqual(r['terminal_state'], 'quarantine')

    def test_metadata_only_is_not_quarantine_and_grants_only_download(self):
        r = self.decide(status='quarantine', reasons=['not_production_index_family'])
        self.assertEqual(r['terminal_state'], 'metadata_only')
        self.assertEqual(r['purposes']['download'], 'yes')
        for p in ('index', 'train', 'distill', 'redistribute', 'external_teacher'):
            self.assertEqual(r['purposes'][p], 'unknown')

    def test_safety_quarantine_is_not_downgraded_to_metadata_only(self):
        r = self.decide(status='quarantine', reasons=['safety_or_sensitive_scope_requires_review'])
        self.assertEqual(r['terminal_state'], 'quarantine')

    def test_lexical_relation_is_linked_not_deleted_or_factual_equivalence(self):
        cid = 'c' * 64
        linked = {cid: dict(canonical_chunk_id='d' * 64, hamming_distance=3,
                            relation='potential_shared_evidence_family_not_factual_equivalence',
                            basis='frozen_lexical_near_relation_not_factual_equivalence')}
        r = df.decide(row(cid=cid), self.rights, set(), linked, set())
        self.assertEqual(r['terminal_state'], 'duplicate_linked')
        self.assertIsNotNone(r['duplicate_relation'])
        self.assertIn('frozen_lexical_near_relation_checked', r['decision_method'])
        self.assertEqual(r['purposes']['train'], 'unknown')

    def test_relations_with_number_or_condition_difference_are_not_linked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lines = [
                dict(left_chunk_id='1' * 64, right_chunk_id='2' * 64, hamming_distance=3,
                     relation='potential_shared_evidence_family_not_factual_equivalence',
                     number_or_condition_difference=False),
                dict(left_chunk_id='3' * 64, right_chunk_id='4' * 64, hamming_distance=2,
                     relation='potential_shared_evidence_family_not_factual_equivalence',
                     number_or_condition_difference=True),
            ]
            (root / 'relations.jsonl').write_text(
                '\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')
            linked = df.duplicate_index(root, {'lexical_relations': {'path': 'relations.jsonl'}})
            self.assertEqual(list(linked), ['2' * 64])
            self.assertNotIn('4' * 64, linked)
            self.assertIn('not_factual_equivalence', linked['2' * 64]['basis'])

    def test_config_key_contract_is_consistent(self):
        self.assertIn('readiness_report', df.INPUT_KEYS)
        self.assertNotIn('readiness_manifest', df.INPUT_KEYS)
        config = Path('configs/data/data-foundation-20261105-01.json')
        if config.is_file():
            cfg = json.loads(config.read_text(encoding='utf-8'))
            self.assertEqual(cfg['schema_version'], df.VERSION)
            self.assertTrue(all(k in cfg for k in df.INPUT_KEYS))
            self.assertTrue(all(set(('path', 'sha256', 'bytes', 'mtime_ns')) <= set(cfg[k])
                                for k in df.INPUT_KEYS))

    def test_six_purposes_are_independent(self):
        self.assertEqual(len(df.PURPOSES), 6)
        self.assertEqual(set(df.PURPOSES),
                         {'download', 'index', 'train', 'distill', 'redistribute', 'external_teacher'})
        self.assertEqual(len(df.STATES), 4)


if __name__ == '__main__':
    unittest.main()
