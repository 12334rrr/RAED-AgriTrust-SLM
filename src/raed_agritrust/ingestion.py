"""Turn an already-fetched HTML document into provenance-tracked chunks.

This module deliberately does NOT fetch anything. Downloading is a separate,
gated step: what may be downloaded is decided by the source ledger, not by a
parser. The caller supplies the raw bytes together with where they came from and
when they were fetched, and this module produces blocks and chunks that carry
that provenance forward so a retrieved chunk can always be traced back to its
source document.

Parsing is standard-library ``html.parser`` only. That is enough for the
relatively plain article pages published by Chinese government bodies, and it
keeps the core runtime dependency-free. It is not a general web-scraping
toolkit: pages that build their content in JavaScript will yield nothing here,
which is the honest outcome rather than a reason to add a headless browser.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Iterable, Sequence

from .text import Tokenizer

SKIP_TAGS = frozenset({
    "script", "style", "noscript", "template", "svg", "head",
    # Site chrome. <header> is deliberately NOT skipped: government pages
    # sometimes wrap the article's own <h1> in it, and dropping that would lose
    # the document title path for every chunk below it.
    "nav", "footer", "aside", "form", "button", "select", "option", "iframe",
})
BLOCK_TAGS = frozenset({"p", "li", "dd", "dt", "blockquote", "figcaption", "pre", "td", "th"})
HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}

# Recurring Chinese government CMS furniture: breadcrumb trails, share bars,
# print/font-size controls and per-page metadata lines. These carry no
# regulation content. They are matched against a whole collapsed block.
DEBRIS_PATTERNS = (
    re.compile(r"当前位置[:：]"),
    re.compile(r"首页\s*[>＞]\s*\S+\s*[>＞]"),
    re.compile(r"^(日期|时间|来源|作者|编辑|责任编辑|审核|发布时间)[:：]"),
    re.compile(r"^(大|中|小)\s*字\s*体|打印本页|【打印】|【关闭】"),
    re.compile(r"扫描分享|分享到|二维码"),
    re.compile(r"^(上一篇|下一篇|相关文章|热点文章|推荐阅读)"),
    re.compile(r"版权所有|网站标识码|ICP备"),
    re.compile(r"^(主办|承办|协办)单位"),
)


@dataclass
class Block:
    """One paragraph-level unit of text with the headings it sits under."""

    text: str
    title_path: tuple[str, ...]
    order: int

    def is_meaningful(self, min_chars: int) -> bool:
        return len(self.text.strip()) >= min_chars


@dataclass
class Chunk:
    """A retrieval unit cut from one document, keeping its source coordinates."""

    chunk_id: str
    doc_id: str
    text: str
    title_path: tuple[str, ...]
    token_count: int
    block_orders: tuple[int, ...]
    source_url: str
    fetched_at: str
    source_sha256: str
    oversized: bool = False


@dataclass
class Document:
    """The provenance record every chunk produced from one fetch shares."""

    doc_id: str
    source_url: str
    fetched_at: str
    source_sha256: str
    title: str
    blocks: list[Block] = field(default_factory=list)


class _TextExtractor(HTMLParser):
    """Collect paragraph blocks under a running stack of headings."""

    def __init__(self, *, min_chars: int) -> None:
        super().__init__(convert_charrefs=True)
        self.min_chars = min_chars
        self.title = ""
        self._in_title = False
        self._in_heading = False
        self._heading_depth = 1
        self._heading_parts: list[str] = []
        self._headings: list[str] = []
        self._skipped: list[str] = []
        self._current: list[str] = []
        self._in_table_row = False
        self._table_row: list[str] = []
        self._blocks: list[Block] = []

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skipped.append(tag)
            return
        if tag == "title":
            self._in_title = True
            return
        if tag in HEADING_TAGS:
            self._flush()
            self._in_heading = True
            self._heading_depth = HEADING_TAGS[tag]
            self._heading_parts = []
            return
        if tag == "table":
            self._flush()
            return
        if tag == "tr":
            self._flush()
            self._table_row = []
            self._in_table_row = True
            return
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skipped:
            self._skipped.pop()
            return
        if tag == "title":
            self._in_title = False
            return
        if tag in HEADING_TAGS:
            self._in_heading = False
            heading = self._collapse(self._heading_parts)
            self._heading_parts = []
            if heading:
                while len(self._headings) >= self._heading_depth:
                    self._headings.pop()
                self._headings.append(heading)
            return
        if tag == "tr" and self._in_table_row:
            row = " | ".join(part for part in self._table_row if part)
            self._table_row = []
            self._in_table_row = False
            if row:
                self._emit(row)
            return
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skipped:
            return
        if self._in_heading:
            self._heading_parts.append(data)
            return
        if self._in_table_row:
            self._table_row.append(self._collapse([data]))
            return
        self._current.append(data)

    def finish(self) -> tuple[str, list[Block]]:
        self._flush()
        return self._collapse([self.title]), self._blocks

    def _flush(self):
        text = self._collapse(self._current)
        self._current = []
        if text:
            self._emit(text)

    def _emit(self, text: str):
        self._blocks.append(Block(text=text, title_path=tuple(self._headings),
                                  order=len(self._blocks)))

    @staticmethod
    def _collapse(parts: Iterable[str]) -> str:
        return " ".join("".join(parts).split())


def extract_blocks(
    html: str,
    *,
    doc_id: str,
    source_url: str,
    fetched_at: str,
    min_chars: int = 1,
    skip_chrome: bool = True,
) -> Document:
    """Parse one HTML document into a provenance-carrying :class:`Document`.

    ``skip_chrome`` drops two classes of noise that real government pages carry
    and that a clean test fixture never shows: everything published before the
    first heading (masthead, breadcrumbs, login bars), and the recurring CMS
    debris lines (share bars, font-size controls, copyright footers). When a
    page has no headings at all the first rule is skipped, because otherwise a
    heading-less page would yield nothing.
    """
    if not doc_id:
        raise ValueError("doc_id must not be empty")
    if not source_url:
        raise ValueError("source_url must not be empty")
    if not fetched_at:
        raise ValueError("fetched_at must not be empty; callers pass the time, not the parser")
    extractor = _TextExtractor(min_chars=min_chars)
    extractor.feed(html)
    extractor.close()
    title, blocks = extractor.finish()
    meaningful = [block for block in blocks if block.is_meaningful(min_chars)]
    if skip_chrome:
        meaningful = _drop_chrome(meaningful)
    return Document(
        doc_id=doc_id,
        source_url=source_url,
        fetched_at=fetched_at,
        source_sha256=hashlib.sha256(html.encode("utf-8")).hexdigest(),
        title=title,
        blocks=meaningful,
    )


def _drop_chrome(blocks: list[Block]) -> list[Block]:
    """Drop masthead content and CMS debris without touching real clauses."""
    kept: list[Block] = []
    seen_heading = any(block.title_path for block in blocks)
    started = not seen_heading
    for block in blocks:
        if not started:
            if block.title_path:
                started = True
            else:
                continue
        if any(pattern.search(block.text) for pattern in DEBRIS_PATTERNS):
            continue
        kept.append(block)
    return kept


def chunk_document(
    document: Document,
    *,
    tokenizer: Tokenizer,
    target_tokens: int = 512,
    max_tokens: int = 1024,
) -> list[Chunk]:
    """Pack consecutive blocks into chunks under a token budget.

    A block is never cut in half. A single block longer than ``max_tokens``
    becomes its own chunk flagged ``oversized`` rather than being silently
    truncated, because a truncated regulation clause or pesticide dose row is
    worse than a long chunk. Consecutive chunks share no text by default; the
    overlap lives in ``configs/baseline.json`` as a retrieval-layer concern and
    is deliberately not introduced here until there is evidence it helps.
    """
    if target_tokens < 1:
        raise ValueError("target_tokens must be at least 1")
    if max_tokens < target_tokens:
        raise ValueError("max_tokens must not be smaller than target_tokens")

    chunks: list[Chunk] = []
    current_text: list[str] = []
    current_title: tuple[str, ...] = ()
    current_orders: list[int] = []
    current_tokens = 0

    def flush():
        nonlocal current_text, current_title, current_orders, current_tokens
        if not current_text:
            return
        text = "\n".join(current_text)
        chunks.append(
            Chunk(
                chunk_id=f"{document.doc_id}#c{len(chunks) + 1:03d}",
                doc_id=document.doc_id,
                text=text,
                title_path=current_title,
                token_count=current_tokens,
                block_orders=tuple(current_orders),
                source_url=document.source_url,
                fetched_at=document.fetched_at,
                source_sha256=document.source_sha256,
            )
        )
        current_text, current_title, current_orders, current_tokens = [], (), [], 0

    for block in document.blocks:
        tokens = len(tokenizer.tokenize(block.text))
        if tokens > max_tokens:
            flush()
            chunks.append(
                Chunk(
                    chunk_id=f"{document.doc_id}#c{len(chunks) + 1:03d}",
                    doc_id=document.doc_id,
                    text=block.text,
                    title_path=block.title_path,
                    token_count=tokens,
                    block_orders=(block.order,),
                    source_url=document.source_url,
                    fetched_at=document.fetched_at,
                    source_sha256=document.source_sha256,
                    oversized=True,
                )
            )
            continue
        if current_tokens and current_tokens + tokens > target_tokens:
            flush()
        if not current_text:
            current_title = block.title_path
        current_text.append(block.text)
        current_orders.append(block.order)
        current_tokens += tokens
    flush()
    return chunks


def chunk_html(
    html: str,
    *,
    doc_id: str,
    source_url: str,
    fetched_at: str,
    tokenizer: Tokenizer,
    target_tokens: int = 512,
    max_tokens: int = 1024,
    min_chars: int = 1,
) -> tuple[Document, list[Chunk]]:
    """Convenience wrapper: parse then chunk in one call."""
    document = extract_blocks(
        html, doc_id=doc_id, source_url=source_url, fetched_at=fetched_at, min_chars=min_chars
    )
    chunks = chunk_document(
        document, tokenizer=tokenizer, target_tokens=target_tokens, max_tokens=max_tokens
    )
    return document, chunks
