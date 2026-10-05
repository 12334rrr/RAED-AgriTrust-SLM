"""Tests for the dense embedding path (hashing stand-in and bge-m3 adapter)."""

import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from raed_agritrust.embedding import (
    BgeM3Embedder,
    HashingEmbedder,
    cosine_similarity,
)


def _l2_norm(vector: list[float]) -> float:
    return math.sqrt(math.fsum(value * value for value in vector))


class HashingEmbedderTests(unittest.TestCase):
    def setUp(self):
        self.embedder = HashingEmbedder()

    def test_identifier_and_default_dimensions(self):
        self.assertEqual(
            self.embedder.embedder_id, "hashing-embedder-v1-not-a-semantic-model"
        )
        self.assertEqual(self.embedder.dimensions, 64)

    def test_encode_is_deterministic_across_calls_and_instances(self):
        texts = ["水稻纹枯病防治要点", "Pesticide dose conversion 20 percent"]
        first = HashingEmbedder().encode(texts)
        second = HashingEmbedder().encode(texts)
        self.assertEqual(first, second)
        self.assertEqual(self.embedder.encode(texts), first)

    def test_vector_length_matches_configured_dimensions(self):
        for text in ["示例作物甲", "BM25 dense fusion", ""]:
            self.assertEqual(len(self.embedder.encode([text])[0]), 64)
        wide = HashingEmbedder(dimensions=96)
        self.assertEqual(wide.dimensions, 96)
        self.assertEqual(len(wide.encode(["示例作物甲"])[0]), 96)

    def test_vectors_are_l2_normalised(self):
        texts = ["水稻", "wheat and rice cropping", "示例药剂X 与 示例药剂Y 的对照"]
        for vector in self.embedder.encode(texts):
            self.assertAlmostEqual(_l2_norm(vector), 1.0, places=9)
        self.assertTrue(all(isinstance(value, float) for value in vector))

    def test_batch_size_does_not_change_results(self):
        texts = ["水稻", "小麦", "玉米螟", "docs/requirements.md"]
        self.assertEqual(
            self.embedder.encode(texts, batch_size=1),
            self.embedder.encode(texts, batch_size=8),
        )

    def test_featureless_text_yields_zero_vector(self):
        for text in ["", "   \t\n", "!!! ---"]:
            self.assertEqual(self.embedder.encode([text])[0], [0.0] * 64)

    def test_distinct_texts_yield_distinct_vectors(self):
        rice, wheat = self.embedder.encode(["水稻", "小麦"])
        self.assertNotEqual(rice, wheat)

    def test_rejects_non_positive_dimensions(self):
        for dimensions in (0, -1):
            with self.assertRaises(ValueError):
                HashingEmbedder(dimensions=dimensions)

    def test_rejects_non_positive_batch_size(self):
        with self.assertRaises(ValueError):
            self.embedder.encode(["水稻"], batch_size=0)


class CosineSimilarityTests(unittest.TestCase):
    def test_identical_unit_vectors_score_one(self):
        vector = HashingEmbedder().encode(["水稻纹枯病"])[0]
        self.assertAlmostEqual(cosine_similarity(vector, vector), 1.0, places=9)

    def test_orthogonal_vectors_score_zero(self):
        self.assertEqual(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)

    def test_opposite_vectors_score_minus_one(self):
        self.assertEqual(cosine_similarity([1.0, 0.0], [-1.0, 0.0]), -1.0)

    def test_similarity_is_scale_invariant(self):
        self.assertAlmostEqual(cosine_similarity([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]), 1.0)

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            cosine_similarity([1.0, 2.0], [1.0, 2.0, 3.0])

    def test_zero_vector_raises(self):
        with self.assertRaises(ValueError):
            cosine_similarity([0.0, 0.0], [1.0, 0.0])
        with self.assertRaises(ValueError):
            cosine_similarity([1.0, 0.0], [0.0, 0.0])


class BgeM3EmbedderTests(unittest.TestCase):
    def setUp(self):
        repo = Path(__file__).resolve().parents[1]
        scratch = (repo / ".cache/test-tmp").resolve()
        if not scratch.is_relative_to(repo):
            raise ValueError("Test scratch directory must stay inside the repository")
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_missing_model_path_raises_runtime_error(self):
        missing = self.root / "does-not-exist"
        with self.assertRaises(RuntimeError) as context:
            BgeM3Embedder(model_path=str(missing))
        message = str(context.exception)
        self.assertIn("scripts/fetch_model.py", message)
        self.assertIn(str(missing), message)

    def test_hidden_size_mismatch_raises_runtime_error(self):
        model_dir = self.root / "wrong-architecture"
        model_dir.mkdir()
        (model_dir / "config.json").write_text(
            '{"hidden_size": 768, "model_type": "some_other_model"}',
            encoding="utf-8",
        )
        with self.assertRaises(RuntimeError) as context:
            BgeM3Embedder(model_path=str(model_dir))
        self.assertIn("hidden_size", str(context.exception))

    def test_missing_config_json_raises_runtime_error(self):
        model_dir = self.root / "empty-directory"
        model_dir.mkdir()
        with self.assertRaises(RuntimeError) as context:
            BgeM3Embedder(model_path=str(model_dir))
        self.assertIn("config.json", str(context.exception))


class ImportIsolationTests(unittest.TestCase):
    def test_in_process_import_does_not_pull_torch(self):
        self.assertNotIn("torch", sys.modules)
        self.assertNotIn("FlagEmbedding", sys.modules)

    def test_subprocess_import_does_not_pull_ml_stack(self):
        repo = Path(__file__).resolve().parents[1]
        code = (
            "import sys\n"
            "import raed_agritrust.embedding as embedding\n"
            "banned = ('torch', 'transformers', 'FlagEmbedding')\n"
            "leaked = [name for name in banned if name in sys.modules]\n"
            "assert not leaked, 'ML stack leaked on import: ' + repr(leaked)\n"
            "print('ok')\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            cwd=str(repo),
            env=dict(os.environ, PYTHONPATH=str(repo / "src")),
        )
        self.assertEqual(
            result.returncode, 0, f"import isolation check failed:\n{result.stderr}"
        )
        self.assertEqual(result.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
