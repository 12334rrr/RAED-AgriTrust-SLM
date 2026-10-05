import math
import unittest

from raed_agritrust import metrics


class HitAndRecallTests(unittest.TestCase):
    def test_hit_is_a_per_query_indicator_not_a_share(self):
        # Three of the top five are relevant, but Hit@5 is still exactly 1.0.
        ranked = ["a", "b", "c", "d", "e"]
        self.assertEqual(metrics.hit_at_k(ranked, {"a", "b", "c"}, 5), 1.0)
        # Only one of the top five is relevant, and Hit@5 is still exactly 1.0.
        self.assertEqual(metrics.hit_at_k(ranked, {"c"}, 5), 1.0)

    def test_hit_respects_the_cutoff(self):
        self.assertEqual(metrics.hit_at_k(["a", "b"], {"b"}, 1), 0.0)
        self.assertEqual(metrics.hit_at_k(["a", "b"], {"b"}, 2), 1.0)

    def test_hit_on_empty_ranking_or_empty_relevant_set(self):
        self.assertEqual(metrics.hit_at_k([], {"a"}, 5), 0.0)
        self.assertEqual(metrics.hit_at_k(["a"], set(), 5), 0.0)

    def test_recall_and_precision(self):
        ranked = ["a", "b", "c", "d"]
        relevant = {"b", "d", "z"}
        self.assertAlmostEqual(metrics.recall_at_k(ranked, relevant, 4), 2 / 3)
        self.assertAlmostEqual(metrics.recall_at_k(ranked, relevant, 2), 1 / 3)
        self.assertAlmostEqual(metrics.precision_at_k(ranked, relevant, 2), 0.5)

    def test_precision_denominator_is_the_shorter_window(self):
        # k exceeds the ranking length, so the denominator is len(ranked) == 1.
        self.assertAlmostEqual(metrics.precision_at_k(["a"], {"a"}, 5), 1.0)

    def test_precision_on_empty_ranking(self):
        self.assertEqual(metrics.precision_at_k([], {"a"}, 5), 0.0)

    def test_recall_rejects_an_empty_relevant_set(self):
        with self.assertRaises(ValueError):
            metrics.recall_at_k(["a"], set(), 5)

    def test_mrr(self):
        self.assertAlmostEqual(metrics.mrr_at_k(["x", "a"], {"a"}, 5), 0.5)
        self.assertEqual(metrics.mrr_at_k(["x", "a"], {"a"}, 1), 0.0)
        self.assertEqual(metrics.mrr_at_k(["x"], {"a"}, 5), 0.0)

    def test_negative_k_is_rejected(self):
        for function in (
            lambda: metrics.hit_at_k(["a"], {"a"}, -1),
            lambda: metrics.recall_at_k(["a"], {"a"}, -1),
            lambda: metrics.precision_at_k(["a"], {"a"}, -1),
            lambda: metrics.mrr_at_k(["a"], {"a"}, -1),
            lambda: metrics.ndcg_at_k(["a"], {"a": 1.0}, -1),
        ):
            with self.assertRaises(ValueError):
                function()


class NdcgTests(unittest.TestCase):
    def test_binary_relevant_at_rank_two(self):
        # ranked ["b", "a"], relevance {"a": 1, "b": 0}
        # gain(a) = 2**1 - 1 = 1, gain(b) = 0
        # DCG  = 0/log2(2) + 1/log2(3) = 0.6309297535714574
        # IDCG = 1/log2(2)            = 1.0
        # nDCG = 0.6309297535714574
        value = metrics.ndcg_at_k(["b", "a"], {"a": 1.0, "b": 0.0}, 2)
        self.assertAlmostEqual(value, 0.6309297535714574, places=10)

    def test_graded_relevance_hand_computed(self):
        # ranked ["b", "a"], relevance {"a": 2, "b": 1}
        # gain(a) = 2**2 - 1 = 3, gain(b) = 2**1 - 1 = 1
        # DCG  = 1/log2(2) + 3/log2(3) = 1 + 1.8927892607143721 = 2.8927892607143721
        # IDCG = 3/log2(2) + 1/log2(3) = 3 + 0.6309297535714574 = 3.6309297535714574
        # nDCG = 2.8927892607143721 / 3.6309297535714574 = 0.7967075809905066
        expected = (1 / math.log2(2) + 3 / math.log2(3)) / (3 / math.log2(2) + 1 / math.log2(3))
        value = metrics.ndcg_at_k(["b", "a"], {"a": 2.0, "b": 1.0}, 2)
        self.assertAlmostEqual(value, expected, places=12)
        self.assertEqual(value, 0.7967075809905066)

    def test_perfect_ranking_is_one(self):
        value = metrics.ndcg_at_k(["a", "b"], {"a": 2.0, "b": 1.0}, 2)
        self.assertAlmostEqual(value, 1.0, places=12)

    def test_zero_ideal_gain_returns_zero_instead_of_raising(self):
        self.assertEqual(metrics.ndcg_at_k(["a", "b"], {"a": 0.0, "b": 0.0}, 2), 0.0)
        self.assertEqual(metrics.ndcg_at_k(["a"], {}, 2), 0.0)

    def test_cutoff_truncates_both_actual_and_ideal(self):
        # k = 1 keeps only the first ranked item, so the ideal is the single best judged item.
        value = metrics.ndcg_at_k(["b", "a"], {"a": 2.0, "b": 1.0}, 1)
        self.assertAlmostEqual(value, 1 / 3, places=12)


class DuplicateIdTests(unittest.TestCase):
    """The protocol defines recall and precision over a SET intersection.

    A duplicated id inside the window counts once, so no metric can exceed its
    natural bound just because a retriever repeated a chunk.
    """

    def test_recall_cannot_exceed_one_with_duplicated_ids(self):
        self.assertEqual(metrics.recall_at_k(["a", "a", "b"], {"a", "b"}, 3), 1.0)
        self.assertEqual(metrics.recall_at_k(["a", "a"], {"a", "b"}, 3), 0.5)

    def test_precision_counts_distinct_relevant_ids(self):
        # window has three positions but only one distinct relevant id
        self.assertAlmostEqual(metrics.precision_at_k(["a", "b", "b"], {"b"}, 3), 1 / 3)

    def test_ndcg_cannot_exceed_one_with_duplicated_ids(self):
        value = metrics.ndcg_at_k(["a", "a"], {"a": 2.0}, 2)
        self.assertLessEqual(value, 1.0)
        self.assertAlmostEqual(value, 1.0, places=12)

    def test_duplicate_counts_at_its_first_position_only(self):
        # "a" first appears at rank 2; the copy at rank 3 must not add gain.
        value = metrics.ndcg_at_k(["z", "a", "a"], {"a": 1.0}, 3)
        self.assertAlmostEqual(value, 1 / math.log2(3), places=12)


class AggregationTests(unittest.TestCase):
    def test_mean(self):
        self.assertAlmostEqual(metrics.mean([1.0, 0.0, 1.0, 1.0]), 0.75)

    def test_mean_rejects_empty_input(self):
        with self.assertRaises(ValueError):
            metrics.mean([])

    def test_bootstrap_interval_brackets_the_mean_and_is_deterministic(self):
        values = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0]
        low, high = metrics.bootstrap_mean_ci(values, seed=42, iterations=500)
        self.assertLessEqual(low, metrics.mean(values))
        self.assertLessEqual(metrics.mean(values), high)
        self.assertEqual((low, high), metrics.bootstrap_mean_ci(values, seed=42, iterations=500))

    def test_bootstrap_interval_on_a_constant_sample_is_degenerate(self):
        low, high = metrics.bootstrap_mean_ci([1.0, 1.0, 1.0], seed=1, iterations=200)
        self.assertAlmostEqual(low, 1.0, places=12)
        self.assertAlmostEqual(high, 1.0, places=12)

    def test_bootstrap_rejects_bad_arguments(self):
        with self.assertRaises(ValueError):
            metrics.bootstrap_mean_ci([], seed=1, iterations=10)
        with self.assertRaises(ValueError):
            metrics.bootstrap_mean_ci([1.0], seed=1, iterations=0)
        with self.assertRaises(ValueError):
            metrics.bootstrap_mean_ci([1.0], seed=1, iterations=10, confidence=1.0)

    def test_paired_delta_is_symmetric_under_swapping(self):
        a = [1.0, 0.0, 1.0, 1.0]
        b = [0.0, 0.0, 1.0, 0.0]
        forward = metrics.paired_bootstrap_delta(a, b, seed=7, iterations=400)
        backward = metrics.paired_bootstrap_delta(b, a, seed=7, iterations=400)
        self.assertAlmostEqual(forward[0], -backward[1], places=12)
        self.assertAlmostEqual(forward[1], -backward[0], places=12)

    def test_paired_delta_requires_matching_lengths(self):
        with self.assertRaises(ValueError):
            metrics.paired_bootstrap_delta([1.0], [1.0, 0.0])


if __name__ == "__main__":
    unittest.main()
