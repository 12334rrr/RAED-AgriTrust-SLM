"""Tests for HTML block extraction and provenance-carrying chunking."""

import unittest

from raed_agritrust.ingestion import chunk_document, chunk_html, extract_blocks
from raed_agritrust.text import CjkBigramTokenizer

PAGE = """<!DOCTYPE html>
<html><head><title>农药管理条例</title>
<style>.nav {{ display:none }}</style>
<script>var tracked = 1;</script>
</head>
<body>
<nav><a href="/">首页</a><a href="/list">目录</a></nav>
<h1>农药管理条例</h1>
<h2>第一章 总则</h2>
<p>第一条 为了保证农药质量，保障农产品质量安全，制定本条例。</p>
<p>第二条 本条例适用于农药的登记、生产、经营与使用。</p>
<h2>第二章 农药登记</h2>
<p>第三条 国家实行农药登记制度。</p>
<table>
<tr><th>剂型</th><th>示例含量</th></tr>
<tr><td>示例乳油</td><td>示例数值甲</td></tr>
<tr><td>示例悬浮剂</td><td>示例数值乙</td></tr>
</table>
<h3>第二节 登记资料</h3>
<p>第四条 申请人应当提交登记资料。</p>
<footer>主办单位 示例单位</footer>
</body></html>
"""


class ExtractBlockTests(unittest.TestCase):
    def setUp(self):
        self.doc = extract_blocks(
            PAGE, doc_id="reg-001", source_url="https://example.test/reg/1",
            fetched_at="2026-10-06T01:00:00+08:00",
        )

    def test_title_is_extracted(self):
        self.assertEqual(self.doc.title, "农药管理条例")

    def test_navigation_and_script_debris_are_dropped(self):
        texts = " ".join(block.text for block in self.doc.blocks)
        self.assertNotIn("首页", texts)
        self.assertNotIn("tracked", texts)
        self.assertNotIn("display:none", texts)
        self.assertNotIn("主办单位", texts)

    def test_heading_path_tracks_the_running_stack(self):
        by_text = {block.text: block for block in self.doc.blocks}
        self.assertEqual(by_text["第一条 为了保证农药质量，保障农产品质量安全，制定本条例。"].title_path,
                         ("农药管理条例", "第一章 总则"))
        self.assertEqual(by_text["第三条 国家实行农药登记制度。"].title_path,
                         ("农药管理条例", "第二章 农药登记"))
        self.assertEqual(by_text["第四条 申请人应当提交登记资料。"].title_path,
                         ("农药管理条例", "第二章 农药登记", "第二节 登记资料"))

    def test_heading_text_does_not_leak_into_a_block(self):
        texts = [block.text for block in self.doc.blocks]
        for heading in ("农药管理条例", "第一章 总则", "第二章 农药登记", "第二节 登记资料"):
            self.assertNotIn(heading, texts, f"heading {heading!r} was emitted as a block")

    def test_table_is_rendered_as_pipe_rows(self):
        texts = [block.text for block in self.doc.blocks]
        self.assertIn("剂型 | 示例含量", texts)
        self.assertIn("示例乳油 | 示例数值甲", texts)
        self.assertIn("示例悬浮剂 | 示例数值乙", texts)

    def test_provenance_is_recorded(self):
        self.assertEqual(self.doc.doc_id, "reg-001")
        self.assertEqual(self.doc.source_url, "https://example.test/reg/1")
        self.assertEqual(self.doc.fetched_at, "2026-10-06T01:00:00+08:00")
        self.assertEqual(len(self.doc.source_sha256), 64)

    def test_source_sha_changes_with_content(self):
        other = extract_blocks(PAGE.replace("第一条", "第一条 "), doc_id="reg-001",
                               source_url="https://example.test/reg/1",
                               fetched_at="2026-10-06T01:00:00+08:00")
        self.assertNotEqual(self.doc.source_sha256, other.source_sha256)

    def test_required_provenance_arguments_are_enforced(self):
        for kwargs in (
            {"doc_id": "", "source_url": "u", "fetched_at": "t"},
            {"doc_id": "d", "source_url": "", "fetched_at": "t"},
            {"doc_id": "d", "source_url": "u", "fetched_at": ""},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    extract_blocks(PAGE, **kwargs)

    def test_chrome_is_dropped_when_it_precedes_the_first_heading(self):
        messy = (
            "<html><head><title>t</title></head><body>"
            "<div>当前位置： 首页 > 法规 > 农药</div>"
            "<div>【打印】 【关闭】 字号： 小 中 大</div>"
            "<h1>条例标题</h1>"
            "<p>第一条 这是真正的条文内容。</p>"
            "<div>上一篇： 某某办法</div>"
            "<div>主办单位 示例单位 版权所有</div>"
            "</body></html>"
        )
        doc = extract_blocks(messy, doc_id="d", source_url="u", fetched_at="t")
        texts = [block.text for block in doc.blocks]
        self.assertEqual(texts, ["第一条 这是真正的条文内容。"])

    def test_chrome_filter_can_be_disabled(self):
        messy = (
            "<html><body><div>当前位置： 首页 > 法规</div>"
            "<h1>标题</h1><p>第一条 条文。</p></body></html>"
        )
        doc = extract_blocks(messy, doc_id="d", source_url="u", fetched_at="t",
                             skip_chrome=False)
        texts = " ".join(block.text for block in doc.blocks)
        self.assertIn("当前位置", texts)

    def test_page_without_headings_still_yields_blocks(self):
        plain = "<html><body><p>没有标题的纯文本页面。</p></body></html>"
        doc = extract_blocks(plain, doc_id="d", source_url="u", fetched_at="t")
        self.assertEqual([block.text for block in doc.blocks], ["没有标题的纯文本页面。"])


class ChunkDocumentTests(unittest.TestCase):
    def make_document(self, paragraphs, **kwargs):
        html = "<html><body>" + "".join(f"<p>{text}</p>" for text in paragraphs) + "</body></html>"
        return extract_blocks(html, doc_id=kwargs.pop("doc_id", "doc-1"),
                              source_url=kwargs.pop("url", "https://example.test/d"),
                              fetched_at="2026-10-06T01:00:00+08:00")

    def test_chunks_carry_provenance_and_ids(self):
        document = self.make_document(["第一段内容", "第二段内容"])
        chunks = chunk_document(document, tokenizer=CjkBigramTokenizer(), target_tokens=512)
        self.assertEqual([chunk.chunk_id for chunk in chunks], ["doc-1#c001"])
        chunk = chunks[0]
        self.assertEqual(chunk.doc_id, "doc-1")
        self.assertEqual(chunk.source_url, "https://example.test/d")
        self.assertEqual(chunk.block_orders, (0, 1))
        self.assertTrue(chunk.text.startswith("第一段内容"))
        self.assertGreater(chunk.token_count, 0)

    def test_token_budget_is_respected_and_blocks_are_never_split(self):
        paragraphs = [f"第{n}段 " + "内容" * 30 for n in range(1, 9)]
        document = self.make_document(paragraphs)
        chunks = chunk_document(document, tokenizer=CjkBigramTokenizer(),
                                target_tokens=60, max_tokens=200)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(chunk.token_count, 200)
            self.assertEqual(chunk.token_count,
                             len(CjkBigramTokenizer().tokenize(chunk.text)))
            # a block is never cut in half, so each source paragraph appears intact
            for order in chunk.block_orders:
                self.assertIn(document.blocks[order].text, chunk.text)

    def test_oversized_block_becomes_its_own_flagged_chunk(self):
        huge = "长" * 3000
        document = self.make_document([huge, "短段落"])
        chunks = chunk_document(document, tokenizer=CjkBigramTokenizer(),
                                target_tokens=50, max_tokens=100)
        oversized = [chunk for chunk in chunks if chunk.oversized]
        self.assertEqual(len(oversized), 1)
        self.assertGreater(oversized[0].token_count, 100)
        self.assertIn("短段落", " ".join(chunk.text for chunk in chunks))

    def test_max_tokens_smaller_than_target_is_rejected(self):
        document = self.make_document(["内容"])
        with self.assertRaises(ValueError):
            chunk_document(document, tokenizer=CjkBigramTokenizer(),
                           target_tokens=100, max_tokens=50)

    def test_chunk_html_is_the_composed_path(self):
        document, chunks = chunk_html(
            PAGE, doc_id="reg-002", source_url="https://example.test/reg/2",
            fetched_at="2026-10-06T01:00:00+08:00", tokenizer=CjkBigramTokenizer(),
        )
        self.assertEqual(document.doc_id, "reg-002")
        self.assertTrue(chunks)
        self.assertTrue(all(chunk.doc_id == "reg-002" for chunk in chunks))
        self.assertTrue(all(chunk.source_sha256 == document.source_sha256 for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
