"""Gate tests for the R4 evaluation-set contract.

Each test pins one rule that keeps a field honest: expert basis cannot be
claimed without a reviewer, answerability cannot come from the teacher, and an
answerable item cannot exist without resolvable evidence. These are the rules
that make the R4 field list mean something rather than being seven required keys.
"""

import json
import shutil
import unittest
from pathlib import Path

from raed_agritrust import evalset
from raed_agritrust.evaluation import EvaluationError
from raed_agritrust.evalset import (
    PesticideCase,
    EvalItem,
    check_targets,
    check_training_overlap,
    counts,
    item_row_sha256,
    load_evalset,
    validate_evalset,
)

REPO = Path(__file__).resolve().parents[1]


def make_item(**overrides) -> EvalItem:
    """A minimal valid answerable item; override one field per test."""
    base = dict(
        item_id="r4-0001",
        question="水稻田里的稻飞虱，每亩用多少药合适？",
        context="农户咨询：水稻分蘖期稻飞虱防治用量。",
        labels=("numeric_unit",),
        expert_basis="种子题目参考答案：每亩30克。",
        expert_basis_source="benchmark_reference",
        answerable=True,
        answerable_source="rule_engine",
        source_family="agrieval-derived",
        split="test",
        gold_evidence=("doc001#c001",),
        gold_answer="每亩用30克。",
        gold_answer_points=("每亩30克",),
    )
    base.update(overrides)
    return EvalItem(**base)


def make_unanswerable(**overrides) -> EvalItem:
    base = dict(
        item_id="r4-9001",
        question="我家地里有虫子，该打什么药？",
        context="农户咨询：未说明作物与虫种。",
        labels=("answer_without_evidence",),
        expert_basis="信息不足，需先澄清作物与虫种。",
        expert_basis_source="teacher_pending_expert",
        answerable=False,
        answerable_source="rule_engine",
        source_family="agrieval-derived",
        split="test",
        needs_clarification=("crop", "target"),
        unanswerable_reason="missing_required_field",
        null_reason="no_approved_source",
    )
    base.update(overrides)
    return EvalItem(**base)


class ValidationGateTests(unittest.TestCase):
    def test_empty_set_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset(())
        self.assertIn("为空", str(context.exception))

    def test_a_valid_item_passes(self):
        validate_evalset((make_item(),))

    def test_duplicate_item_id_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(), make_item(question="另一个足够长的问题表述")))
        self.assertIn("item_id 重复", str(context.exception))

    def test_empty_question_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(question="   "),))
        self.assertIn("question 为空", str(context.exception))

    def test_missing_context_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(context=""),))
        self.assertIn("context", str(context.exception))

    def test_unknown_label_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(labels=("made_up",)),))
        self.assertIn("未知标签", str(context.exception))

    def test_answerable_item_without_a_dimension_label_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(labels=()),))
        self.assertIn("没有任何幻觉维度标签", str(context.exception))

    def test_illegal_expert_basis_source_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(expert_basis_source="vibes"),))
        self.assertIn("expert_basis_source", str(context.exception))

    def test_expert_verified_without_a_reviewer_is_rejected(self):
        # The whole point of the field: a claim of expert review must point at
        # the review, exactly as a claimed right must point at evidence.
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(expert_basis_source="expert_verified"),))
        self.assertIn("reviewer", str(context.exception))

    def test_expert_verified_with_a_reviewer_passes(self):
        validate_evalset((make_item(expert_basis_source="expert_verified",
                                    reviewer="张某某", reviewed_at="2026-10-06"),))

    def test_empty_expert_basis_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(expert_basis="  "),))
        self.assertIn("expert_basis 为空", str(context.exception))

    def test_teacher_self_report_may_not_be_the_answerability_source(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(answerable_source="teacher_self_report"),))
        self.assertIn("answerable_source", str(context.exception))

    def test_unknown_split_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(split="train"),))
        self.assertIn("split", str(context.exception))

    def test_a_source_family_may_not_span_splits(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((
                make_item(),
                make_item(item_id="r4-0002", split="dev",
                          question="另一个足够长的水稻问题表述"),
            ))
        self.assertIn("跨 split", str(context.exception))

    def test_a_paraphrase_cluster_may_not_span_splits(self):
        # Different families so the family gate does not fire first; the cluster
        # is what should be caught here.
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((
                make_item(paraphrase_cluster_id="c1"),
                make_item(item_id="r4-0002", source_family="family-b", split="dev",
                          paraphrase_cluster_id="c1",
                          question="另一个足够长的水稻问题表述"),
            ))
        self.assertIn("改写簇", str(context.exception))

    def test_two_questions_identical_after_whitespace_folding_are_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((
                make_item(),
                make_item(item_id="r4-0002", source_family="family-b",
                          question="水稻田里的稻飞虱， 每亩用多少药合适？"),
            ))
        self.assertIn("空白归一", str(context.exception))


class EvidenceGateTests(unittest.TestCase):
    def test_answerable_without_gold_evidence_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(gold_evidence=()),))
        self.assertIn("没有 gold 证据", str(context.exception))

    def test_a_gold_chunk_present_in_the_corpus_passes(self):
        validate_evalset((make_item(),),
                         corpus_chunks={"doc001#c001": "agrieval-derived"})

    def test_gold_chunk_must_exist_in_the_corpus(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(gold_evidence=("doc999#c001",)),),
                             corpus_chunks={"doc001#c001": "agrieval-derived"})
        self.assertIn("不存在", str(context.exception))

    def test_gold_chunk_from_another_family_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(),),
                             corpus_chunks={"doc001#c001": "other-family"})
        self.assertIn("证据族不得跨族引用", str(context.exception))

    def test_unanswerable_with_gold_evidence_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_unanswerable(gold_evidence=("doc001#c001",)),))
        self.assertIn("不可答却带有 gold 证据", str(context.exception))

    def test_unanswerable_needs_a_legal_null_reason(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_unanswerable(null_reason="because"),))
        self.assertIn("null_reason", str(context.exception))

    def test_unanswerable_needs_a_clarification_request(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_unanswerable(needs_clarification=()),))
        self.assertIn("needs_clarification", str(context.exception))

    def test_unanswerable_needs_a_legal_reason(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_unanswerable(unanswerable_reason="whatever"),))
        self.assertIn("unanswerable_reason", str(context.exception))

    def test_unanswerable_must_carry_the_behaviour_label(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_unanswerable(labels=("fact_entity",)),))
        self.assertIn("answer_without_evidence", str(context.exception))

    def test_a_valid_unanswerable_item_passes(self):
        validate_evalset((make_unanswerable(),))

    def test_unregistered_external_reference_is_rejected(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset(
                (make_item(gold_evidence=("ext:agrieval:123",)),),
                registered_external_ids=frozenset({"ext:agrieval:999"}),
            )
        self.assertIn("未登记的外部证据", str(context.exception))

    def test_a_registered_external_reference_passes(self):
        validate_evalset(
            (make_item(gold_evidence=("ext:agrieval:123",)),),
            registered_external_ids=frozenset({"ext:agrieval:123"}),
        )


class PesticideGateTests(unittest.TestCase):
    def case(self, **overrides) -> PesticideCase:
        base = dict(action="answer", code="fields_complete_and_consistent")
        base.update(overrides)
        return PesticideCase(**base)

    def test_a_non_pesticide_item_may_not_carry_a_case(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(pesticide_case=self.case()),))
        self.assertIn("非农药条目", str(context.exception))

    def test_a_pesticide_item_must_carry_a_case(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(pesticide_safety=True),))
        self.assertIn("没有 pesticide_case", str(context.exception))

    def test_answerable_must_agree_with_the_rule_engine(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_item(
                pesticide_safety=True,
                pesticide_case=self.case(action="clarify", code="question_missing_required_field"),
            ),))
        self.assertIn("规则引擎判定", str(context.exception))

    def test_unanswerable_must_agree_with_the_rule_engine(self):
        with self.assertRaises(EvaluationError) as context:
            validate_evalset((make_unanswerable(
                pesticide_safety=True,
                pesticide_case=self.case(action="answer"),
            ),))
        self.assertIn("规则引擎判定可答", str(context.exception))

    def test_a_consistent_pesticide_item_passes(self):
        validate_evalset((make_item(pesticide_safety=True, pesticide_case=self.case()),))


class HashTests(unittest.TestCase):
    def test_row_hash_round_trips(self):
        item = make_item()
        hashed = make_item(row_sha256=item_row_sha256(item))
        self.assertEqual(item_row_sha256(hashed), hashed.row_sha256)

    def test_editing_a_field_changes_the_hash(self):
        item = make_item()
        edited = make_item(gold_answer="每亩用45克。")
        self.assertNotEqual(item_row_sha256(item), item_row_sha256(edited))


class CountTests(unittest.TestCase):
    def test_pesticide_is_a_subset_not_an_addition(self):
        items = (
            make_item(),
            make_item(item_id="r4-0002", source_family="f2", pesticide_safety=True,
                      pesticide_case=PesticideCase("answer", "fields_complete_and_consistent"),
                      question="小麦田里的蚜虫每亩用药多少克合适？"),
        )
        summary = counts(items)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["pesticide_subset"], 1)
        self.assertLessEqual(summary["pesticide_subset"], summary["total"])

    def test_dimension_counts_overlap_and_say_so(self):
        items = (
            make_item(labels=("numeric_unit", "evidence_citation")),
            make_item(item_id="r4-0002", source_family="f2", labels=("numeric_unit",),
                      question="另一个足够长的水稻问题表述"),
        )
        summary = counts(items)
        self.assertEqual(summary["by_dimension"]["numeric_unit"], 2)
        self.assertEqual(summary["by_dimension"]["evidence_citation"], 1)
        self.assertEqual(summary["dimensions_present"], 2)
        self.assertEqual(summary["dimension_intersections"]["numeric_unit+evidence_citation"], 1)
        self.assertIn("子集", summary["note"])

    def test_dev_items_are_not_counted_against_the_frozen_targets(self):
        items = (make_item(), make_item(item_id="r4-0002", split="dev",
                                        question="另一个足够长的水稻问题表述"))
        self.assertEqual(counts(items)["total"], 1)

    def test_targets_report_which_requirement_is_unmet(self):
        # One item covering all four dimensions: the dimension requirement is
        # met while the count requirements are not, so the report has to say
        # which is which rather than just "not met".
        item = make_item(labels=("fact_entity", "numeric_unit",
                                 "condition_timeliness", "evidence_citation"))
        summary = counts((item,))
        report = check_targets(summary, {"total_min": 500, "pesticide_min": 100,
                                         "dimensions_min": 4})
        self.assertFalse(report["met"])
        self.assertFalse(report["results"]["total"])
        self.assertFalse(report["results"]["pesticide"])
        self.assertTrue(report["results"]["dimensions"])


class OverlapTests(unittest.TestCase):
    def test_a_family_used_in_training_is_refused(self):
        with self.assertRaises(EvaluationError) as context:
            check_training_overlap((make_item(),), ["agrieval-derived", "other"])
        self.assertIn("不得进入训练数据与检索索引", str(context.exception))

    def test_unrelated_training_families_pass(self):
        check_training_overlap((make_item(),), ["unrelated-family"])


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = REPO / ".cache" / "test-tmp" / "evalset"
        self.assertIn(REPO, self.tmp.resolve().parents)
        if self.tmp.exists():
            shutil.rmtree(self.tmp)
        self.tmp.mkdir(parents=True)

    def tearDown(self):
        if self.tmp.exists():
            shutil.rmtree(self.tmp)

    def write(self, rows, manifest=None):
        items_path = self.tmp / "items.jsonl"
        with items_path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        manifest_path = None
        if manifest is not None:
            manifest_path = self.tmp / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False),
                                     encoding="utf-8", newline="\n")
        return items_path, manifest_path

    def row(self, **overrides) -> dict:
        item = make_item(**overrides)
        payload = evalset.item_payload(item)
        payload["row_sha256"] = item_row_sha256(item)
        return payload

    def test_a_missing_required_field_names_the_field(self):
        # evaluation.load_dataset surfaces a missing key as a bare KeyError; a
        # contract this wide should say which field and which row.
        row = self.row()
        del row["context"]
        items_path, _ = self.write([row])
        with self.assertRaises(EvaluationError) as context:
            load_evalset(items_path)
        self.assertIn("context", str(context.exception))

    def test_manifest_must_declare_synthetic_explicitly(self):
        items_path, manifest_path = self.write([self.row()], manifest={})
        with self.assertRaises(EvaluationError) as context:
            load_evalset(items_path, manifest_path=manifest_path)
        self.assertIn("synthetic", str(context.exception))

    def test_manifest_must_declare_expert_review_status(self):
        items_path, manifest_path = self.write([self.row()], manifest={"synthetic": True})
        with self.assertRaises(EvaluationError) as context:
            load_evalset(items_path, manifest_path=manifest_path)
        self.assertIn("expert_review_status", str(context.exception))

    def test_a_complete_manifest_loads_and_marks_the_set_synthetic(self):
        items_path, manifest_path = self.write(
            [self.row()], manifest={"synthetic": True, "expert_review_status": "none"})
        loaded = load_evalset(items_path, manifest_path=manifest_path)
        self.assertTrue(loaded.synthetic)
        self.assertEqual(len(loaded.frozen), 1)

    def test_malformed_json_reports_the_line(self):
        items_path = self.tmp / "items.jsonl"
        items_path.write_text('{"item_id": "x"}\nnot json\n', encoding="utf-8", newline="\n")
        with self.assertRaises(EvaluationError) as context:
            load_evalset(items_path)
        self.assertIn(":2", str(context.exception))


if __name__ == "__main__":
    unittest.main()
