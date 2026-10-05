import sys
import unittest

from raed_agritrust.text import TOKENIZER_ID, CjkBigramTokenizer


class CjkBigramTokenizerTests(unittest.TestCase):
    def setUp(self):
        self.tokenizer = CjkBigramTokenizer()

    def test_mixed_sentence_tokens_are_exact(self):
        text = "示例作物甲 ABC123 的要点"
        expected = (
            list("示例作物甲")
            + ["示例", "例作", "作物", "物甲"]
            + ["abc123"]
            + list("的要点")
            + ["的要", "要点"]
        )
        self.assertEqual(self.tokenizer.tokenize(text), expected)

    def test_pure_ascii_splits_on_non_alphanumeric(self):
        self.assertEqual(
            self.tokenizer.tokenize("BM25 / RRF-fusion"), ["bm25", "rrf", "fusion"]
        )

    def test_nfkc_folds_fullwidth_to_ascii(self):
        self.assertEqual(self.tokenizer.tokenize("ＡＢＣ１２３"), ["abc123"])
        self.assertEqual(self.tokenizer.tokenize("20％"), ["20"])

    def test_single_character_cjk_run(self):
        self.assertEqual(self.tokenizer.tokenize("稻"), ["稻"])
        without_unigrams = CjkBigramTokenizer(include_unigrams=False)
        self.assertEqual(without_unigrams.tokenize("稻"), [])
        self.assertEqual(without_unigrams.tokenize("示例作物"), ["示例", "例作", "作物"])

    def test_empty_and_whitespace_only_input(self):
        self.assertEqual(self.tokenizer.tokenize(""), [])
        self.assertEqual(self.tokenizer.tokenize("   \t\n"), [])

    def test_tokenization_is_deterministic(self):
        text = "示例药剂X 与 示例药剂Y 的对照"
        self.assertEqual(self.tokenizer.tokenize(text), self.tokenizer.tokenize(text))

    def test_identifier_is_stable_and_recorded(self):
        self.assertEqual(self.tokenizer.tokenizer_id, TOKENIZER_ID)
        self.assertEqual(TOKENIZER_ID, "cjk-bigram-v1")

    def test_no_third_party_import_is_pulled_in(self):
        self.assertNotIn("numpy", sys.modules)
        self.assertNotIn("torch", sys.modules)


if __name__ == "__main__":
    unittest.main()
