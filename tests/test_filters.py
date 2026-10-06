"""Tests for the three-way filter.

The load-bearing property is the one asserted by ``SignalsNeverDecideTests``: an
LLM verdict is recorded and never moves the accept/reject decision. The rest pin
each rule stage, including the two that catch the cheapest ways to poison an
evaluation set - a dose that changes between a question and its paraphrase, and a
dose attached to the wrong subject.
"""

import unittest

from raed_agritrust.evalset import EvalItem, item_row_sha256
from raed_agritrust.filters import (
    STAGE_CONSISTENCY,
    STAGE_FORMAT,
    STAGE_GROUNDING,
    apply_three_way_filter,
    summarize_filter_results,
)

CORPUS = {
    "doc001#c001": "水稻分蘖期防治稻飞虱，每亩用吡虫啉30克，兑水30升喷雾。",
    "doc001#c002": "二化螟防治每亩用杀虫单45克。",
}


def make_item(**overrides) -> EvalItem:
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
        gold_answer="每亩用吡虫啉30克。",
        gold_answer_points=("稻飞虱每亩30克",),
    )
    base.update(overrides)
    return EvalItem(**base)


def stage(result, name):
    return next(verdict for verdict in result.verdicts if verdict.stage == name)


class FormatSafetyTests(unittest.TestCase):
    def test_a_well_formed_item_passes(self):
        result = apply_three_way_filter(make_item(), corpus_text=CORPUS)
        self.assertTrue(result.accepted, result.as_dict())

    def test_a_short_question_is_rejected(self):
        result = apply_three_way_filter(make_item(question="打什么药"), corpus_text=CORPUS)
        self.assertFalse(result.accepted)
        self.assertEqual(stage(result, STAGE_FORMAT).code, "question_too_short")

    def test_an_over_long_question_is_rejected(self):
        result = apply_three_way_filter(make_item(question="水稻" * 300), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_FORMAT).code, "question_too_long")

    def test_an_empty_context_is_rejected(self):
        result = apply_three_way_filter(make_item(context=""), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_FORMAT).code, "empty_context")

    def test_prompt_leakage_is_rejected(self):
        result = apply_three_way_filter(
            make_item(question="请只输出 JSON：水稻稻飞虱每亩用药多少克？"), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_FORMAT).code, "prompt_leakage")

    def test_credential_shaped_text_is_rejected(self):
        # Anything shaped like a key is treated as a leak, not as content.
        result = apply_three_way_filter(
            make_item(gold_answer="sk-abcdefghijklmnopqrstuvwxyz012345"), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_FORMAT).code, "credential_shaped_text")

    def test_a_tampered_row_is_rejected(self):
        item = make_item()
        tampered = make_item(gold_answer="改过的答案", row_sha256=item_row_sha256(item))
        result = apply_three_way_filter(tampered, corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_FORMAT).code, "row_hash_mismatch")

    def test_an_intact_row_hash_passes(self):
        item = make_item()
        result = apply_three_way_filter(
            make_item(row_sha256=item_row_sha256(item)), corpus_text=CORPUS)
        self.assertTrue(stage(result, STAGE_FORMAT).passed)


class GroundingTests(unittest.TestCase):
    def test_an_unanswerable_item_is_not_grounded_against(self):
        item = make_item(answerable=False, gold_evidence=(), labels=("answer_without_evidence",),
                         needs_clarification=("crop",), unanswerable_reason="missing_required_field",
                         null_reason="no_approved_source")
        result = apply_three_way_filter(item, corpus_text=CORPUS)
        self.assertTrue(stage(result, STAGE_GROUNDING).passed)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "not_answerable")

    def test_missing_evidence_is_rejected(self):
        result = apply_three_way_filter(make_item(gold_evidence=()), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "missing_evidence_ref")

    def test_an_external_reference_skips_the_stage_with_a_recorded_reason(self):
        # Not silently passed: the skip is a named outcome so the subset can be
        # excluded from any grounding-rate claim.
        result = apply_three_way_filter(
            make_item(gold_evidence=("ext:agrieval:19",)), corpus_text=CORPUS)
        self.assertTrue(result.accepted)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "external_benchmark_reference")

    def test_unresolvable_evidence_is_rejected(self):
        result = apply_three_way_filter(make_item(gold_evidence=("doc999#c001",)),
                                        corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "evidence_not_resolvable")

    def test_an_item_with_no_claims_is_rejected(self):
        result = apply_three_way_filter(
            make_item(gold_answer="", gold_answer_points=()), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "no_claims_to_ground")

    def test_a_numeric_claim_absent_from_the_evidence_is_rejected(self):
        result = apply_three_way_filter(
            make_item(gold_answer_points=("稻飞虱每亩99克",)), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "unsupported_claim:0")

    def test_a_numeric_claim_attached_to_the_wrong_subject_is_rejected(self):
        # The number and unit are in the corpus, but they belong to 二化螟. This
        # is the failure a plain "does the number appear" check would miss.
        result = apply_three_way_filter(
            make_item(gold_answer_points=("稻飞虱每亩45克",)), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "unsupported_claim:0")

    def test_a_supported_numeric_claim_passes(self):
        result = apply_three_way_filter(make_item(), corpus_text=CORPUS)
        self.assertTrue(stage(result, STAGE_GROUNDING).passed)

    def test_a_text_claim_below_the_overlap_threshold_is_rejected(self):
        result = apply_three_way_filter(
            make_item(gold_answer_points=("建议采用生物防治与轮作倒茬措施",)),
            corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_GROUNDING).code, "unsupported_claim:0")

    def test_a_supported_text_claim_passes(self):
        result = apply_three_way_filter(
            make_item(gold_answer_points=("水稻分蘖期防治稻飞虱",)), corpus_text=CORPUS)
        self.assertTrue(stage(result, STAGE_GROUNDING).passed)


class ConsistencyTests(unittest.TestCase):
    def test_an_answerable_item_without_a_label_is_rejected(self):
        result = apply_three_way_filter(make_item(labels=()), corpus_text=CORPUS)
        self.assertEqual(stage(result, STAGE_CONSISTENCY).code, "label_answer_mismatch")

    def test_a_paraphrase_that_changes_the_dose_is_rejected(self):
        # The cheapest way to poison a set: reword the question and quietly move
        # the number. No text-similarity check would notice.
        original = make_item(paraphrase_cluster_id="c1")
        paraphrase = make_item(
            item_id="r4-0002", is_paraphrase=True, paraphrase_cluster_id="c1",
            question="水稻分蘖期稻飞虱，每亩施用吡虫啉45克可以吗？",
            gold_answer="每亩用吡虫啉30克。",
        )
        result = apply_three_way_filter(paraphrase, corpus_text=CORPUS,
                                        twin_items=(original,))
        self.assertEqual(stage(result, STAGE_CONSISTENCY).code, "dose_mutated_in_paraphrase")

    def test_a_paraphrase_that_keeps_the_dose_passes(self):
        original = make_item(paraphrase_cluster_id="c1")
        paraphrase = make_item(
            item_id="r4-0002", is_paraphrase=True, paraphrase_cluster_id="c1",
            question="稻飞虱在分蘖期防治，每亩用吡虫啉多少克？",
            gold_answer="每亩用吡虫啉30克。",
        )
        result = apply_three_way_filter(paraphrase, corpus_text=CORPUS,
                                        twin_items=(original,))
        self.assertTrue(stage(result, STAGE_CONSISTENCY).passed, result.as_dict())

    def test_a_twin_answer_that_disagrees_is_rejected(self):
        original = make_item(paraphrase_cluster_id="c1")
        paraphrase = make_item(
            item_id="r4-0002", is_paraphrase=True, paraphrase_cluster_id="c1",
            question="稻飞虱在分蘖期防治，每亩用吡虫啉多少克？",
            gold_answer="每亩用完全不同的另一种药剂一百克。",
        )
        result = apply_three_way_filter(paraphrase, corpus_text=CORPUS,
                                        twin_items=(original,))
        self.assertEqual(stage(result, STAGE_CONSISTENCY).code, "twin_answer_conflict")

    def test_self_consistency_below_a_majority_is_rejected(self):
        draws = ("完全不同的说法甲", "完全不同的说法乙", "每亩用吡虫啉30克。")
        result = apply_three_way_filter(make_item(), corpus_text=CORPUS,
                                        self_consistency_draws=draws)
        self.assertEqual(stage(result, STAGE_CONSISTENCY).code,
                         "self_consistency_below_majority")

    def test_self_consistency_at_a_majority_passes(self):
        draws = ("每亩用吡虫啉30克。", "每亩用吡虫啉30克左右。", "完全不同的说法乙")
        result = apply_three_way_filter(make_item(), corpus_text=CORPUS,
                                        self_consistency_draws=draws)
        self.assertTrue(stage(result, STAGE_CONSISTENCY).passed)


class SignalsNeverDecideTests(unittest.TestCase):
    def test_a_judge_signal_does_not_change_the_decision(self):
        # A judge saying the item is fine cannot rescue a row whose rules failed,
        # and a judge objecting cannot reject a row whose rules passed.
        good = apply_three_way_filter(make_item(), corpus_text=CORPUS)
        self.assertTrue(good.accepted)
        for verdict in good.verdicts:
            self.assertEqual(verdict.signals, ())

        bad = apply_three_way_filter(make_item(gold_evidence=()), corpus_text=CORPUS)
        self.assertFalse(bad.accepted)
        self.assertFalse(any(v.signals for v in bad.verdicts))

    def test_every_stage_runs_even_when_an_earlier_one_fails(self):
        result = apply_three_way_filter(make_item(question="短", gold_evidence=()),
                                        corpus_text=CORPUS)
        self.assertEqual(len(result.verdicts), 3)
        self.assertEqual({v.stage for v in result.verdicts},
                         {STAGE_FORMAT, STAGE_GROUNDING, STAGE_CONSISTENCY})


class SummaryTests(unittest.TestCase):
    def test_the_summary_separates_external_references(self):
        results = [
            apply_three_way_filter(make_item(), corpus_text=CORPUS),
            apply_three_way_filter(make_item(item_id="r4-0002", source_family="f2",
                                             gold_evidence=("ext:agrieval:19",),
                                             question="另一个足够长的水稻问题表述"),
                                   corpus_text=CORPUS),
            apply_three_way_filter(make_item(item_id="r4-0003", source_family="f3",
                                             gold_evidence=(),
                                             question="第三个足够长的水稻问题表述"),
                                   corpus_text=CORPUS),
        ]
        summary = summarize_filter_results(results)
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["accepted"], 2)
        self.assertEqual(summary["rejected"], 1)
        self.assertEqual(summary["external_benchmark_reference"], 1)
        self.assertIn("missing_evidence_ref", summary["rejection_reasons"])
        self.assertIn("排除", summary["note"])


if __name__ == "__main__":
    unittest.main()
