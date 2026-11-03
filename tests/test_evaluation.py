import json
import tempfile
import unittest
from pathlib import Path

from raed_agritrust.evaluation import (
    PROTOCOL_VERSION,
    SCOPE_EXPERIMENT,
    SCOPE_HARNESS,
    EvaluationError,
    evaluate,
    load_dataset,
    validate_dataset,
)
from raed_agritrust.retrieval import BM25Index, BM25Retriever
from raed_agritrust.text import CjkBigramTokenizer

CORPUS = [
    {"chunk_id": "doc001#c001", "doc_id": "doc001", "text": "示例作物甲的栽培要点说明",
     "split": "test", "source_id": "fixture-a"},
    {"chunk_id": "doc001#c002", "doc_id": "doc001", "text": "示例作物甲的施肥条件说明",
     "split": "test", "source_id": "fixture-a"},
    {"chunk_id": "doc002#c001", "doc_id": "doc002", "text": "示例作物乙的栽培要点说明",
     "split": "test", "source_id": "fixture-b"},
    {"chunk_id": "doc003#c001", "doc_id": "doc003", "text": "示例作物丙的训练语料内容",
     "split": "train", "source_id": "fixture-c"},
]

QUERIES = [
    {"query_id": "q001", "question": "示例作物甲的栽培要点是什么", "split": "test",
     "answerable": True, "crop": None, "region": None, "notes": ""},
    {"query_id": "q002", "question": "示例作物乙的栽培要点是什么", "split": "test",
     "answerable": True, "crop": None, "region": None, "notes": ""},
    {"query_id": "q003", "question": "完全不存在的示例实体怎么处理", "split": "test",
     "answerable": False, "crop": None, "region": None, "notes": "语料中无对应证据"},
]

QRELS = [
    {"query_id": "q001", "chunk_id": "doc001#c001", "relevance": 2},
    {"query_id": "q002", "chunk_id": "doc002#c001", "relevance": 2},
]


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        repo = Path(__file__).resolve().parents[1]
        scratch = (repo / ".cache/test-tmp").resolve()
        if not scratch.is_relative_to(repo):
            raise ValueError("Test scratch directory must stay inside the repository")
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.corpus = self.write("corpus.jsonl", CORPUS)
        self.queries = self.write("queries.jsonl", QUERIES)
        self.qrels = self.write("qrels.jsonl", QRELS)

    def write(self, name, rows, *, directory=None):
        path = (directory or self.root) / name
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return path

    def manifest(self, **overrides):
        payload = {"schema_version": "1.0", "name": "fixture", "synthetic": True}
        payload.update(overrides)
        path = self.root / "manifest.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def load(self, **kwargs):
        return load_dataset(self.corpus, self.queries, self.qrels, **kwargs)

    def retriever(self, dataset):
        index = BM25Index(
            [(chunk.chunk_id, chunk.text) for chunk in dataset.corpus], CjkBigramTokenizer()
        )
        return BM25Retriever(index, retriever_id="bm25-fixture")

    def test_happy_path_report_shape(self):
        dataset = self.load(manifest_path=self.manifest())
        report = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_HARNESS, k_values=(1, 5))
        self.assertEqual(report["protocol_version"], PROTOCOL_VERSION)
        self.assertEqual(report["result_scope"], SCOPE_HARNESS)
        self.assertTrue(report["synthetic_corpus"])
        self.assertEqual(report["dataset"]["answerable_queries"], 2)
        self.assertEqual(report["dataset"]["unanswerable_queries"], 1)
        self.assertEqual(report["dataset"]["evaluation_split"], "test")
        self.assertEqual(report["dataset"]["qrels_rows"], 2)
        entry = report["retrievers"][0]
        self.assertEqual(entry["retriever_id"], "bm25-fixture")
        for key in ("hit@1", "hit@5", "recall@5", "ndcg@5", "mrr@5"):
            self.assertIn(key, entry["metrics"])
        self.assertIn("hit@5", entry["confidence_intervals"])

    def test_unanswerable_queries_are_excluded_from_the_metric_denominator(self):
        dataset = self.load(manifest_path=self.manifest())
        report = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_HARNESS, k_values=(5,))
        entry = report["retrievers"][0]
        self.assertEqual(len(entry["per_query"]), 2)
        self.assertEqual(entry["unanswerable"]["count"], 1)
        self.assertEqual(
            [row["query_id"] for row in entry["unanswerable"]["rows"]], ["q003"]
        )

    def test_metrics_are_reproducible(self):
        dataset = self.load(manifest_path=self.manifest())
        first = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_HARNESS, k_values=(5,))
        second = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_HARNESS, k_values=(5,))
        self.assertEqual(first["retrievers"][0]["metrics"], second["retrievers"][0]["metrics"])
        self.assertEqual(first["config_sha256"], second["config_sha256"])

    def test_synthetic_corpus_cannot_be_reported_as_an_experiment(self):
        dataset = self.load(manifest_path=self.manifest())
        with self.assertRaises(EvaluationError):
            evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_EXPERIMENT)

    def test_real_corpus_may_be_reported_as_an_experiment(self):
        dataset = self.load(manifest_path=self.manifest(synthetic=False))
        report = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_EXPERIMENT)
        self.assertEqual(report["result_scope"], SCOPE_EXPERIMENT)
        self.assertFalse(report["synthetic_corpus"])

    def test_unknown_scope_is_rejected(self):
        dataset = self.load()
        with self.assertRaises(EvaluationError):
            evaluate(dataset, [self.retriever(dataset)], scope="whatever")

    def test_primary_k_must_be_one_of_k_values(self):
        dataset = self.load()
        with self.assertRaises(EvaluationError):
            evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_HARNESS,
                     k_values=(1, 3), primary_k=5)

    def test_judged_chunk_outside_the_evaluation_split_is_rejected(self):
        self.write("qrels.jsonl", QRELS + [
            {"query_id": "q001", "chunk_id": "doc003#c001", "relevance": 1}
        ])
        with self.assertRaises(EvaluationError) as context:
            self.load()
        self.assertIn("泄漏", str(context.exception))

    def test_non_evaluation_split_query_is_rejected(self):
        self.write("queries.jsonl", [dict(QUERIES[0], split="dev"), QUERIES[1], QUERIES[2]])
        with self.assertRaises(EvaluationError) as context:
            self.load()
        self.assertIn("test", str(context.exception))

    def test_answerable_query_without_judgements_is_rejected(self):
        self.write("qrels.jsonl", [QRELS[0]])
        with self.assertRaises(EvaluationError):
            self.load()

    def test_unanswerable_query_with_judgements_is_rejected(self):
        self.write("qrels.jsonl", QRELS + [
            {"query_id": "q003", "chunk_id": "doc001#c001", "relevance": 1}
        ])
        with self.assertRaises(EvaluationError):
            self.load()

    def test_pending_or_string_answerability_is_not_coerced_to_refusal(self):
        for value in (None, 'false', 'true', 0, 1):
            with self.subTest(value=value):
                self.write('queries.jsonl', [dict(QUERIES[0], answerable=value), *QUERIES[1:]])
                with self.assertRaises(EvaluationError):self.load()

    def test_graded_relevance_is_not_coerced_or_overwritten(self):
        for grade in (None, True, -1, 1.7, '2'):
            with self.subTest(grade=grade):
                self.write('qrels.jsonl', [dict(QRELS[0], relevance=grade), QRELS[1]])
                with self.assertRaises(EvaluationError):self.load()
        for duplicate in (QRELS[0], dict(QRELS[0], relevance=0)):
            self.write('qrels.jsonl', QRELS+[duplicate])
            with self.assertRaises(EvaluationError):self.load()

    def test_answerable_query_requires_positive_relevance_but_zero_grades_can_be_retained(self):
        self.write('qrels.jsonl', [dict(QRELS[0], relevance=0), QRELS[1]])
        with self.assertRaises(EvaluationError):self.load()
        self.write('qrels.jsonl', QRELS+[dict(query_id='q001', chunk_id='doc002#c001', relevance=0)])
        dataset=self.load();self.assertEqual(dataset.qrels['q001']['doc002#c001'],0)

    def test_qrels_pointing_at_an_unknown_chunk_is_rejected(self):
        self.write("qrels.jsonl", QRELS + [
            {"query_id": "q002", "chunk_id": "doc999#c001", "relevance": 1}
        ])
        with self.assertRaises(EvaluationError):
            self.load()

    def test_qrels_pointing_at_an_unknown_query_is_rejected(self):
        self.write("qrels.jsonl", QRELS + [
            {"query_id": "q999", "chunk_id": "doc001#c001", "relevance": 1}
        ])
        with self.assertRaises(EvaluationError):
            self.load()

    def test_duplicate_chunk_id_is_rejected(self):
        self.write("corpus.jsonl", CORPUS + [CORPUS[0]])
        with self.assertRaises(EvaluationError):
            self.load()

    def test_document_spanning_two_splits_is_rejected(self):
        self.write("corpus.jsonl", CORPUS + [
            {"chunk_id": "doc001#c003", "doc_id": "doc001", "text": "跨split内容",
             "split": "train", "source_id": "fixture-a"}
        ])
        with self.assertRaises(EvaluationError):
            self.load()

    def test_invalid_jsonl_line_is_reported_with_its_position(self):
        path = self.root / "broken.jsonl"
        path.write_text('{"chunk_id": "x"}\nnot json\n', encoding="utf-8")
        with self.assertRaises(EvaluationError):
            load_dataset(path, self.queries, self.qrels)

    def test_validate_dataset_accepts_a_directly_constructed_dataset(self):
        dataset = self.load()
        validate_dataset(dataset)  # must not raise

    def test_experiment_scope_requires_a_manifest_declaring_synthetic_false(self):
        dataset = self.load()  # no manifest supplied at all
        with self.assertRaises(EvaluationError) as context:
            evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_EXPERIMENT)
        self.assertIn("清单", str(context.exception))

    def test_manifest_that_is_silent_about_synthetic_is_rejected(self):
        silent = self.root / "silent-manifest.json"
        silent.write_text(json.dumps({"schema_version": "1.0", "name": "x"},
                                     ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(EvaluationError) as context:
            self.load(manifest_path=silent)
        self.assertIn("synthetic", str(context.exception))

    def test_manifest_with_non_boolean_synthetic_is_rejected(self):
        lying = self.root / "lying-manifest.json"
        lying.write_text(json.dumps({"schema_version": "1.0", "synthetic": "false"},
                                    ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(EvaluationError):
            self.load(manifest_path=lying)

    def test_experiment_scope_with_an_explicit_real_corpus_manifest_is_allowed(self):
        dataset = self.load(manifest_path=self.manifest(synthetic=False))
        report = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_EXPERIMENT)
        self.assertEqual(report["result_scope"], SCOPE_EXPERIMENT)

    def test_harness_scope_still_works_without_a_manifest(self):
        dataset = self.load()  # no manifest: harness validation stays available
        report = evaluate(dataset, [self.retriever(dataset)], scope=SCOPE_HARNESS)
        self.assertEqual(report["result_scope"], SCOPE_HARNESS)
        self.assertFalse(report["synthetic_corpus"])

    def test_retriever_returning_duplicate_ids_is_rejected(self):
        from raed_agritrust.retrieval import RankedChunk

        class DuplicateRetriever:
            retriever_id = "duplicate-retriever"

            def retrieve(self, question, top_k):
                return [
                    RankedChunk("doc001#c001", 1.0, 1),
                    RankedChunk("doc001#c001", 0.5, 2),
                ]

        dataset = self.load()
        with self.assertRaises(EvaluationError) as context:
            evaluate(dataset, [DuplicateRetriever()], scope=SCOPE_HARNESS)
        self.assertIn("重复", str(context.exception))


if __name__ == "__main__":
    unittest.main()
