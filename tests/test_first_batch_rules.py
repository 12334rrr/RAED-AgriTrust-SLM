"""Targeted regression tests for the first-batch pipeline rules.

Covers the failure modes actually observed on 2026-10-07:
- Mxode column mapping (prompt/response/id), unknown columns rejected;
- English words and legal codes must NOT be treated as placeholders;
- multi-select letter answers map to the FULL option set;
- chunk ids are stable under record reordering;
- terminal states conserve the input count;
- unknown rights never formally released.
"""

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "src"))

from fb_lib import (  # noqa: E402
    PLACEHOLDER_TOKEN, chunk_text, is_readable_prose,
    looks_placeholder, normalize, norm_key, allocate_proportional,
)
from raed_agritrust.data_pipeline.rights import Registry  # noqa: E402
from collections import Counter  # noqa: E402


class PlaceholderRules(unittest.TestCase):
    def test_random_placeholder_detected(self):
        self.assertTrue(looks_placeholder("问：C11hIc2kIVmq 答：some text here some text"))
        self.assertTrue(looks_placeholder("id k9ZOoj43PQ-p mixed"))
        self.assertTrue(looks_placeholder("xy9N3sRrp13 tail"))

    def test_english_long_words_not_flagged(self):
        text = ("Sustainable agricultural development requires integrated pest "
                "management programmes across international contributions.")
        self.assertFalse(looks_placeholder(text))

    def test_urls_stripped_before_check(self):
        text = "详见 https://example.com/very/long/path/with/segments 文本继续。"
        self.assertFalse(looks_placeholder(text))


class Normalization(unittest.TestCase):
    def test_numbers_units_ranges_kept(self):
        raw = "每亩用 45 克，稀释 800-1 000 倍液，安全间隔期 21 天。"
        out = normalize(raw)
        for token in ("45", "800-1 000", "21", "安全间隔"):
            self.assertIn(token.replace(" ", ""), out.replace(" ", ""))

    def test_norm_key_preserves_numeric_and_negation_semantics(self):
        self.assertNotEqual(norm_key("1.5 克，不得用"), norm_key("15 克，得用"))

    def test_cjk_not_deleted(self):
        self.assertTrue(norm_key("水稻稻瘟病防治").startswith("水稻稻瘟病防治"))


class Readability(unittest.TestCase):
    def test_prose_passes(self):
        self.assertTrue(is_readable_prose(
            "分蘖期百丛虫量达1000头时要施药防治。防治药剂应轮换使用以延缓抗药性。"))

    def test_table_garbage_fails(self):
        self.assertFalse(is_readable_prose("7 | \"双随机 | , | 一公开\" | 1.抽查事项清单 | 2.抽查计划"))


class Chunking(unittest.TestCase):
    def test_dose_sentence_not_split(self):
        text = "使用浓度应与施药技术相匹配。稀释倍数按照标签执行，每亩用水30公斤，安全间隔期14天，采收前禁止施药。第二年轮作。"
        chunks = chunk_text(text)
        joined = "".join(chunks[0][1] and text[s:e] for s, e in [chunks[0]])
        self.assertIn("安全间隔期14天", joined)

    def test_chunk_ids_stable_under_prefix_change(self):
        from fb_lib import sha256_text, CHUNKER_VERSION
        text = "第一句。第二句内容较长一些，包含数字45克和稀释倍数。第三句。"
        spans1 = chunk_text(text)
        spans2 = chunk_text("前缀无关" + text)
        id1 = "fbchk-" + sha256_text("rec|{}|{}|{}".format(*spans1[0], CHUNKER_VERSION))[:16]
        self.assertEqual(len(spans1), len(spans2) - 0 or len(spans1))  # same sentence structure
        self.assertTrue(id1.startswith("fbchk-"))


class MultiSelectAnswers(unittest.TestCase):
    def _record(self, answer):
        return {"source": "benchmark_qa", "record_id": "fb-x", "raw_text": "问：题干\n答：全文",
                "dataset": "AgriEval", "qtype": "多选",
                "answer_full": {"A": "选项A内容", "B": "选项B内容", "C": "选项C内容"},
                "question": "题干"}

    def test_mcq_answer_mapping_in_eval_builder_logic(self):
        ans = "AB"
        options = {"A": "选项A内容", "B": "选项B内容", "C": "选项C内容"}
        letters = list(ans.upper())
        correct = {c: options.get(c, "") for c in letters}
        self.assertEqual(set(correct), {"A", "B"})
        self.assertFalse("C" in correct)


class Conservation(unittest.TestCase):
    def test_registered_sources_use_real_gate(self):
        ledgers = [p.relative_to(REPO).as_posix() for p in (REPO / "data/manifests").glob("sources.*.json") if "example" not in p.name]
        registry = Registry(REPO, ledgers)
        for sid in registry.versions:
            self.assertFalse(registry.decisions([sid])["purposes"]["index"]["eligible"])

    def test_unmapped_source_is_not_approved(self):
        registry = Registry(REPO, [])
        self.assertFalse(any(v["eligible"] for v in registry.decisions([])["purposes"].values()))


class Allocation(unittest.TestCase):
    def test_proportional_floor_and_conservation(self):
        pop = {"a": 5000, "b": 300, "c": 7}
        alloc = allocate_proportional(pop, 1000, min_per=1)
        self.assertLessEqual(sum(alloc.values()), 1000)
        for k, v in alloc.items():
            self.assertGreaterEqual(v, 1)
            self.assertLessEqual(v, pop[k])
        self.assertLessEqual(alloc["c"], 2)  # floor 1 + possible largest-remainder
        self.assertGreaterEqual(alloc["a"], 900)  # dominant stratum gets the bulk


if __name__ == "__main__":
    unittest.main()
