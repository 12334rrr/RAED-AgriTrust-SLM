"""新获取知识的统一检索演示（stage-4 前的临时查询层）。

覆盖：农知 12 万条（摘要层）、CropDP 3,523 实体（隔离区，演示用）、
ADI 表 640、农药公告 195、国标目录 435。
纯标准库：CJK 二元倒排索引 + 覆盖度打分。
正式版由 data-unify + 检索管线替换。
"""

from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")


def bigrams(text: str) -> set[str]:
    t = re.sub(r"<[^>]+>", "", str(text))
    t = re.sub(r"\s+", "", t)
    return {t[i:i + 2] for i in range(len(t) - 1)} if len(t) > 1 else {t}


def load_docs():
    docs = []
    # 农知摘要层
    p = REPO / "data/raw/external/nongzhi/search_results.jsonl"
    if p.exists():
        for line in p.open(encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            ab = re.sub(r"<[^>]+>", "", str(r.get("abstract") or ""))
            text = f"{r.get('title')}。{ab}"
            if len(text) < 40:
                continue
            docs.append({"src": "农知摘要层", "title": str(r.get("title"))[:60],
                         "text": text[:800], "ref": str(r.get("journalName") or "")[:30]
                         + " " + str(r.get("year") or "")})
    # CropDP（隔离区：演示/复核用，正式入库待许可）
    for f in sorted(glob.glob(str(REPO / "data/raw/external/cropdp-kg/data*.xls"))):
        try:
            import pandas as pd
            df = pd.ExcelFile(f).parse(0)
        except ImportError:
            break
        for _, r in df.iterrows():
            text = f"{r.get('名称')}（{r.get('英文名')}）。为害症状：{r.get('为害症状')} 防治：{r.get('防治')}"
            docs.append({"src": "CropDP[隔离:许可未知]", "title": str(r.get("名称"))[:60],
                         "text": text[:900], "ref": "CropDP-KG"})
    # ADI 表
    p = REPO / "data/raw/standards/aqsc/adi_table.jsonl"
    if p.exists():
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            docs.append({"src": "ADI标准(NYT2874-2025)", "title": f"{r['name_cn']} ADI",
                         "text": f"{r['name_cn']}（{r['name_en']}）每日允许摄入量 ADI={r['adi_mg_kg_bw']} mg/kg bw {r['adi_note']}",
                         "ref": "NY/T 2874-2025"})
    # 农药公告
    p = REPO / "data/raw/external/chinapesticide/announcements.jsonl"
    if p.exists():
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            docs.append({"src": "农药登记公告", "title": str(r.get("title"))[:60],
                         "text": str(r.get("info") or "")[:500],
                         "ref": str(r.get("processDate") or "")})
    # 国标目录
    p = REPO / "data/raw/external/openstd/agri_standards_catalog.jsonl"
    if p.exists():
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            cells = r.get("cells") or []
            if len(cells) >= 5:
                docs.append({"src": "国标目录", "title": str(cells[2])[:60],
                             "text": f"{cells[1]} {cells[2]}（{cells[3]}，{cells[4]}）",
                             "ref": cells[1]})
    return docs


def build_index(docs):
    index: dict[str, list[int]] = {}
    for i, d in enumerate(docs):
        for g in bigrams(d["title"] + " " + d["text"][:400]):
            index.setdefault(g, []).append(i)
    return index


def query(docs, index, q: str, top: int = 8):
    qg = bigrams(q)
    scores: dict[int, float] = {}
    for g in qg:
        for i in index.get(g, []):
            scores[i] = scores.get(i, 0) + 1
    ranked = sorted(scores.items(), key=lambda x: -x[1])[:top * 3]
    results = []
    for i, s in ranked:
        d = docs[i]
        # 标题命中加权
        bonus = 3 * len(bigrams(q) & bigrams(d["title"]))
        results.append((s + bonus, d))
    results.sort(key=lambda x: -x[0])
    return results[:top]


def main():
    q = sys.argv[1] if len(sys.argv) > 1 else "玉米的主要病虫害有哪些"
    docs = load_docs()
    index = build_index(docs)
    print(f"[索引] {len(docs)} 篇知识文档", file=sys.stderr)
    for score, d in query(docs, index, q):
        print(f"\n[{score:>4.0f}] ▸{d['src']} | {d['title']}")
        print(f"   {d['text'][:260]}")
        if d["ref"]:
            print(f"   出处: {d['ref']}")


if __name__ == "__main__":
    main()
