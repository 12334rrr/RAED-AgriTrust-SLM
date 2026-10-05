import unittest

from raed_agritrust.retrieval import (
    BM25Index,
    BM25Retriever,
    DenseRetriever,
    HybridRetriever,
    RankedChunk,
    VectorIndex,
    rrf_fuse,
)
from raed_agritrust.text import CjkBigramTokenizer


class FakeEmbedder:
    """Deterministic stand-in; maps a text to a fixed vector by first character."""

    embedder_id = "fake-embedder"
    dimensions = 2

    def __init__(self, table):
        self.table = table

    def encode(self, texts, *, batch_size=8):
        return [self.table[text] for text in texts]


class BM25Tests(unittest.TestCase):
    def setUp(self):
        self.tokenizer = CjkBigramTokenizer()
        self.documents = [
            ("d1", "示例作物甲的栽培要点"),
            ("d2", "示例作物乙的栽培要点"),
            ("d3", "完全无关的内容"),
        ]
        self.index = BM25Index(self.documents, self.tokenizer)

    def test_relevant_document_outranks_the_other_candidates(self):
        hits = self.index.search("示例作物甲", 3)
        self.assertEqual(hits[0].chunk_id, "d1")
        self.assertEqual([hit.rank for hit in hits], list(range(1, len(hits) + 1)))

    def test_unmatched_documents_are_not_returned(self):
        hits = self.index.search("示例作物甲", 10)
        self.assertNotIn("d3", [hit.chunk_id for hit in hits])

    def test_query_with_no_matching_terms_returns_nothing(self):
        self.assertEqual(self.index.search("zzzzz", 5), [])

    def test_scores_are_strictly_positive_and_descending(self):
        hits = self.index.search("栽培要点", 3)
        self.assertTrue(hits)
        self.assertTrue(all(hit.score > 0.0 for hit in hits))
        self.assertEqual([hit.score for hit in hits], sorted((hit.score for hit in hits), reverse=True))

    def test_ties_are_broken_by_chunk_id_so_runs_are_reproducible(self):
        index = BM25Index([("b", "同样的内容"), ("a", "同样的内容")], self.tokenizer)
        hits = index.search("同样的内容", 2)
        self.assertEqual([hit.chunk_id for hit in hits], ["a", "b"])
        self.assertEqual(hits[0].score, hits[1].score)

    def test_search_is_deterministic(self):
        first = self.index.search("示例作物乙", 3)
        second = self.index.search("示例作物乙", 3)
        self.assertEqual(first, second)

    def test_duplicate_chunk_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            BM25Index([("d1", "a"), ("d1", "b")], self.tokenizer)

    def test_empty_chunk_id_is_rejected(self):
        with self.assertRaises(ValueError):
            BM25Index([("", "a")], self.tokenizer)

    def test_parameter_validation(self):
        with self.assertRaises(ValueError):
            BM25Index(self.documents, self.tokenizer, k1=0.0)
        with self.assertRaises(ValueError):
            BM25Index(self.documents, self.tokenizer, b=1.5)
        with self.assertRaises(ValueError):
            self.index.search("示例", 0)

    def test_empty_index_returns_no_hits(self):
        index = BM25Index([], self.tokenizer)
        self.assertEqual(len(index), 0)
        self.assertEqual(index.search("示例", 5), [])

    def test_retriever_adapter_exposes_an_identifier(self):
        retriever = BM25Retriever(self.index, retriever_id="bm25-fixture")
        self.assertEqual(retriever.retriever_id, "bm25-fixture")
        self.assertEqual(retriever.retrieve("示例作物甲", 1)[0].chunk_id, "d1")


class RrfTests(unittest.TestCase):
    def test_missing_from_a_ranking_contributes_nothing(self):
        first = [RankedChunk("a", 9.0, 1), RankedChunk("b", 1.0, 2)]
        second = [RankedChunk("b", 9.0, 1)]
        fused = rrf_fuse([first, second], k=60)
        scores = {hit.chunk_id: hit.score for hit in fused}
        self.assertAlmostEqual(scores["a"], 1 / 61)
        self.assertAlmostEqual(scores["b"], 1 / 62 + 1 / 61)
        self.assertEqual(fused[0].chunk_id, "b")

    def test_weights_scale_each_ranking(self):
        first = [RankedChunk("a", 1.0, 1)]
        second = [RankedChunk("b", 1.0, 1)]
        fused = rrf_fuse([first, second], k=60, weights=[0.0, 2.0])
        self.assertEqual([hit.chunk_id for hit in fused], ["b"])
        self.assertAlmostEqual(fused[0].score, 2 / 61)

    def test_top_k_truncates_the_fused_ranking(self):
        first = [RankedChunk(str(index), 1.0, index) for index in range(1, 6)]
        self.assertEqual(len(rrf_fuse([first], k=60, top_k=3)), 3)

    def test_argument_validation(self):
        with self.assertRaises(ValueError):
            rrf_fuse([[RankedChunk("a", 1.0, 1)]], k=0)
        with self.assertRaises(ValueError):
            rrf_fuse([[RankedChunk("a", 1.0, 1)]], weights=[1.0, 1.0])


class VectorTests(unittest.TestCase):
    def test_exact_nearest_neighbour_ordering(self):
        index = VectorIndex({"a": [1.0, 0.0], "b": [0.0, 1.0], "c": [0.7, 0.7]})
        hits = index.search([1.0, 0.0], 3)
        self.assertEqual([hit.chunk_id for hit in hits], ["a", "c"])

    def test_dimension_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            VectorIndex({"a": [1.0, 0.0], "b": [1.0]})
        index = VectorIndex({"a": [1.0, 0.0]})
        with self.assertRaises(ValueError):
            index.search([1.0, 0.0, 0.0], 1)

    def test_empty_index_is_rejected(self):
        with self.assertRaises(ValueError):
            VectorIndex({})

    def test_dense_retriever_uses_the_embedder(self):
        embedder = FakeEmbedder({"query": [1.0, 0.0]})
        index = VectorIndex({"a": [1.0, 0.0], "b": [0.0, 1.0]})
        retriever = DenseRetriever(embedder, index, retriever_id="dense-fake")
        hits = retriever.retrieve("query", 2)
        self.assertEqual([hit.chunk_id for hit in hits], ["a"])
        self.assertEqual(retriever.retriever_id, "dense-fake")


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.tokenizer = CjkBigramTokenizer()
        self.index = BM25Index(
            [("d1", "示例作物甲的栽培要点"), ("d2", "示例作物乙的栽培要点")], self.tokenizer
        )

    def test_hybrid_fuses_two_lexical_variants(self):
        unigram = BM25Retriever(BM25Index(
            [("d1", "示例作物甲的栽培要点"), ("d2", "示例作物乙的栽培要点")], self.tokenizer
        ), retriever_id="bm25-unigram")
        bigram_only = BM25Retriever(BM25Index(
            [("d1", "示例作物甲的栽培要点"), ("d2", "示例作物乙的栽培要点")],
            CjkBigramTokenizer(include_unigrams=False),
        ), retriever_id="bm25-bigram")
        hybrid = HybridRetriever(
            [(unigram, 1.0), (bigram_only, 1.0)], candidate_k=10, retriever_id="hybrid-fixture"
        )
        hits = hybrid.retrieve("示例作物甲", 2)
        self.assertEqual(hits[0].chunk_id, "d1")
        self.assertEqual(hybrid.retriever_id, "hybrid-fixture")
        self.assertEqual([hit.rank for hit in hits], [1, 2])

    def test_argument_validation(self):
        with self.assertRaises(ValueError):
            HybridRetriever([], candidate_k=10)
        with self.assertRaises(ValueError):
            HybridRetriever([(BM25Retriever(self.index), 1.0)], candidate_k=0)


if __name__ == "__main__":
    unittest.main()
