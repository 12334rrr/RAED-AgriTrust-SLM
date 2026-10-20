"""中文维基百科转储 → 农业相关词条提取（CC BY-SA 4.0，保留署名+相同方式共享义务）。

管线：
  1) 解析 page.sql.gz        → page_id → (namespace, title, is_redirect)
  2) 解析 category.sql.gz    → category_id → category_title
  3) 解析 categorylinks.sql.gz → page_id → [category titles]
  4) 从根类别（农业/农学/畜牧业/渔业/林业/农业科学）BFS 子类别树，
     收集命名空间 0 的文章 page_id
  5) 流式解包 pages-articles XML → 命中页面 → wikitext 清洗 → JSONL
输出：data/raw/external/wikipedia/zh_agri_entries.jsonl
许可：CC BY-SA 4.0（attribution + sharealike 义务记录在每条 _license 字段）。
"""

from __future__ import annotations

import bz2
import gzip
import json
import re
import sys
from collections import deque
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WIKI = REPO / "data/raw/external/wikipedia"
sys.path.insert(0, str(REPO / "scripts"))
from _acquire_common import log_setup  # noqa: E402

# zh 转储规范变体多为繁体——根类别用繁简双形
ROOT_CATEGORIES = ["農業", "农业", "農學", "农学", "種植業", "种植业",
                   "畜牧業", "畜牧业", "漁業", "渔业", "林業", "林业",
                   "農業科學", "农业科学", "糧食", "粮食"]
NS_ARTICLE = 0
NS_CATEGORY = 14


def parse_tuple(line: str) -> list[str] | None:
    """解析单个 SQL 元组行：`(1,4,'标题',0,...),` → 字段列表。"""
    s = line.strip()
    if not (s.startswith("(") and (s.endswith(",") or s.endswith(";"))):
        return None
    s = s[1:-1]
    fields, cur, in_str, esc, depth = [], [], False, False, 0
    for ch in s:
        if in_str:
            cur.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == "'":
                in_str = False
        else:
            if ch == "'":
                in_str = True
                cur.append(ch)
            elif ch == "," and depth == 0:
                fields.append("".join(cur))
                cur = []
            elif ch == "(":
                depth += 1
                cur.append(ch)
            elif ch == ")":
                depth -= 1
                cur.append(ch)
            else:
                cur.append(ch)
    fields.append("".join(cur))
    return fields


def sql_rows(gz_path: Path, table: str):
    """极简 MySQL dump 解析：INSERT 头后的每行一个元组。"""
    header = f"INSERT INTO `{table}` VALUES"
    in_insert = False
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not in_insert:
                if line.startswith(header):
                    in_insert = True
                continue
            s = line.strip()
            if s.startswith("("):
                fields = parse_tuple(s)
                if fields:
                    yield fields
            elif s.startswith(";") or not s:
                in_insert = False


def unquote(v: str) -> str:
    if v and v.startswith("'") and v.endswith("'"):
        v = v[1:-1]
    return (v.replace("\\'", "'").replace('\\"', '"')
             .replace("\\n", "\n").replace("\\\\", "\\"))


def strip_wikitext(text: str) -> str:
    text = re.sub(r"<ref[^>/]*/>", "", text)
    text = re.sub(r"<ref[\s\S]*?</ref>", "", text)
    text = re.sub(r"\{\{[\s\S]*?\}\}", "", text)  # 简单模板剥离（嵌套模板残留可接受）
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"'''?([^']+)'''?", r"\1", text)
    text = re.sub(r"=+([^=]+)=+", r"\1", text)
    text = re.sub(r"^\*|\n\*", "\n- ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def main() -> int:
    logger = log_setup("filter_zhwiki_agri", REPO / "data/interim/acquire-20261011-01/logs")

    # 1) page 表：仅保留 ns0（文章）与 ns14（分类页）——内存友好
    from array import array
    logger.info("parsing page.sql.gz ...")
    ns0 = set()                      # 文章 page_id
    ns0_redir = set()
    cat_page_title = {}              # 分类页 page_id → 分类标题
    for f in sql_rows(WIKI / "zhwiki-20261001-page.sql.gz", "page"):
        if len(f) < 4:
            continue
        pid = int(unquote(f[0]))
        ns = int(unquote(f[1]) or 0)
        title = unquote(f[2])
        redir = unquote(f[3]) == "1"
        if ns == NS_ARTICLE:
            ns0.add(pid)
            if redir:
                ns0_redir.add(pid)
        elif ns == NS_CATEGORY:
            cat_page_title[pid] = title
    logger.info("articles(n0)=%d catpages(n14)=%d", len(ns0), len(cat_page_title))

    # 2) 真实 schema：categorylinks 列序 = (cl_from, cl_sortkey, cl_timestamp,
    #    cl_sortkey_prefix, cl_type, cl_collation_id, cl_target_id) —— 分类以
    #    cl_target_id（分类页 page_id）标识，无 cl_to 列。
    from array import array
    logger.info("streaming categorylinks (single pass, compact arrays) ...")
    cl_from = array("I")
    cl_target = array("I")
    cl_is_page = bytearray()  # 1=page 类型成员
    rx_row = re.compile(r"^\((\d+),'(?:[^'\\]|\\.)*','[^']*','(?:[^'\\]|\\.)*','(\w+)'")
    scanned = 0
    with gzip.open(WIKI / "zhwiki-20261001-categorylinks.sql.gz", "rt",
                   encoding="utf-8", errors="replace") as f:
        in_insert = False
        for line in f:
            if not in_insert:
                if line.startswith("INSERT INTO `categorylinks` VALUES"):
                    in_insert = True
                continue
            s = line.strip()
            if s.startswith("("):
                m = rx_row.match(s)
                if m:
                    cl_from.append(int(m.group(1)) & 0xFFFFFFFF)
                    cl_is_page.append(1 if m.group(2) == "page" else 0)
                    scanned += 1
                    if scanned % 4000000 == 0:
                        logger.info("  scanned %d", scanned)
            elif s.startswith(";"):
                in_insert = False
    # 第二遍拿 cl_target_id（避免单行正则一次抓全部列的回溯开销）
    cl_target = array("I")
    with gzip.open(WIKI / "zhwiki-20261001-categorylinks.sql.gz", "rt",
                   encoding="utf-8", errors="replace") as f:
        in_insert = False
        i = -1
        for line in f:
            if not in_insert:
                if line.startswith("INSERT INTO `categorylinks` VALUES"):
                    in_insert = True
                continue
            s = line.strip()
            if s.startswith("("):
                i += 1
                m = re.search(r",(\d+),\d+\)$", s)
                if m:
                    cl_target.append(int(m.group(1)) & 0xFFFFFFFF)
            elif s.startswith(";"):
                in_insert = False
    logger.info("categorylinks rows: %d", len(cl_from))
    n_catpages = len(cat_page_title)

    # 3) BFS：subcat 行（cl_type≠page 且 cl_from 是分类页）构成 父(target)→子(cl_from) 边
    sub_edges: dict[int, set[int]] = {}
    root_ids = set()
    title_to_pageid = {}
    for pid, t in cat_page_title.items():
        title_to_pageid[t] = pid
    for t in ROOT_CATEGORIES:
        if t in title_to_pageid:
            root_ids.add(t in title_to_pageid and title_to_pageid[t])
    for i in range(len(cl_from)):
        if cl_is_page[i]:
            continue  # 先只建 subcat 边
        member = cl_from[i]
        if member in cat_page_title:  # 成员本身是分类页 → 子分类
            sub_edges.setdefault(cl_target[i], set()).add(member)
    root_ids = {title_to_pageid[t] for t in ROOT_CATEGORIES if t in title_to_pageid}
    in_tree_ids = set(root_ids)
    queue = deque(root_ids)
    while queue:
        cid = queue.popleft()
        for child in sub_edges.get(cid, ()):
            if child not in in_tree_ids:
                in_tree_ids.add(child)
                queue.append(child)
    logger.info("category tree size: %d (roots=%d)", len(in_tree_ids), len(root_ids))

    # 4) 文章成员：cl_type=page 且 target 在树内
    global CL_INDEX
    CL_INDEX.clear()
    article_ids = set()
    for i in range(len(cl_from)):
        if cl_is_page[i] and cl_target[i] in in_tree_ids and cl_from[i] in ns0                 and cl_from[i] not in ns0_redir:
            article_ids.add(cl_from[i])
            CL_INDEX.setdefault(cl_from[i], []).append(cl_target[i])
    logger.info("agri articles: %d", len(article_ids))

    # 5) 流式提取正文
    out_path = WIKI / "zh_agri_entries.jsonl"
    n = 0
    rx_page = re.compile(r"<page>([\s\S]*?)</page>")
    with bz2.open(WIKI / "zhwiki-20261001-pages-articles-multistream.xml.bz2", "rt",
                  encoding="utf-8", errors="replace") as f:
        buf = []
        text = ""
        for chunk in iter(lambda: f.read(1 << 22), ""):
            text += chunk
            pages_xml = rx_page.split(text)
            # split 保留分隔：奇数位为 page 内容
            text = pages_xml[-1] if len(pages_xml) % 2 == 1 else text
            for body in pages_xml[1::2]:
                mid = re.search(r"<id>(\d+)</id>", body)
                if not mid:
                    continue
                pid = int(mid.group(1))
                if pid not in article_ids:
                    continue
                title = re.search(r"<title>([\s\S]*?)</title>", body)
                wtext = re.search(r"<text[\s\S]*?>([\s\S]*?)</text>", body)
                if not title or not wtext:
                    continue
                clean = strip_wikitext(wtext.group(1))
                if len(clean) < 100:
                    continue
                cats = [cat_page_title.get(t, "") for t in cat_row_range(pid)]
                out_path.open("a", encoding="utf-8").write(json.dumps({
                    "pageid": pid, "title": title.group(1),
                    "text": clean[:12000], "categories": cats[:8],
                    "url": f"https://zh.wikipedia.org/wiki/{urllib.parse.quote(title.group(1))}",
                    "_license": "CC BY-SA 4.0 (Wikipedia dump)",
                    "_source_id": "zh-wikipedia-dump",
                }, ensure_ascii=False) + "\n")
                n += 1
                if n % 500 == 0:
                    logger.info("extracted %d entries", n)
        del buf
    logger.info("DONE: %d agri entries -> %s", n, out_path)
    return 0


import urllib.parse  # noqa: E402


CL_INDEX: dict[int, list[int]] = {}


def cat_row_range(pid):
    """该文章命中的树内分类 idx 列表（pass2 预记录）。"""
    return CL_INDEX.get(pid, ())

if __name__ == "__main__":
    sys.exit(main())
