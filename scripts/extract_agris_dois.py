"""AGRIS ODS 本地全量解析：抽取 AGRIS ID / DOI 工作清单 / 库内已有 ID 集。

用途（v3 规范 数据源 B/C/D）：
  1) 解析 data/raw/external/agris_ods/*.xml（1242 文件，CC-BY-4.0，dct:modified 记录于目录），
     产出 records 表（agris_id PK, doi, title, year, types, source, lang）。
  2) 归一化 DOI 集合 → agris_doi_worklist.parquet（OpenAlex/Unpaywall 对齐用）。
  3) --library：扫描 full-unification source_links 侧表，收集 source=AGRIS-ODS 的
     upstream_id 集合 → library_upstream_ids 表（ODS 增量去重用）。

断点：files_done 表逐文件记录；--resume 跳过已完成。
计数全部来自真实文件解析；报告禁止估算。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _acquire_common import (  # noqa: E402
    REPO, Checkpoint, doi_norm, log_setup, load_config, now_iso, run_dirs, write_parquet,
)

DC = "http://purl.org/dc/elements/1.1/"
DCT = "http://purl.org/dc/terms/"
DCTYPES = "http://purl.org/dc/dcmitype/"
REC_TAG = f"{{{DCTYPES}}}BibliographicResource"


def _texts(el, tag: str) -> list[str]:
    return [(t.text or "").strip() for t in el.findall(f"{{{DC}}}{tag}") if (t.text or "").strip()]


def parse_file(path: Path) -> list[dict]:
    recs: list[dict] = []
    for _event, el in ET.iterparse(str(path), events=("end",)):
        if el.tag != REC_TAG:
            continue
        agris_id = el.attrib.get("{http://www.w3.org/XML/1998/namespace}id", "")
        titles = _texts(el, "title")
        descs = _texts(el, "description")
        ids = el.findall(f"{{{DC}}}identifier")
        doi = ""
        url = ""
        for ident in ids:
            v = (ident.text or "").strip()
            it = (ident.attrib.get("type") or "").lower()
            if it == "doi" or (not doi and v.lower().startswith("10.")):
                doi = v
            elif it == "url" or v.startswith("http"):
                url = url or v
        dates = _texts(el, "date")
        types = _texts(el, "type")
        srcs = _texts(el, "source")
        recs.append({
            "agris_id": agris_id,
            "doi": doi_norm(doi),
            "title": titles[0] if titles else "",
            "year": (dates[0][:4] if dates and dates[0][:4].isdigit() else ""),
            "types": ";".join(dict.fromkeys(types))[:200],
            "source": (srcs[0][:300] if srcs else ""),
            "url": url[:500],
            "has_abstract": 1 if descs else 0,
        })
        el.clear()
    return recs


def init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS files_done (
          file TEXT PRIMARY KEY, records INTEGER NOT NULL, parsed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS records (
          agris_id TEXT PRIMARY KEY, file TEXT, doi TEXT NOT NULL DEFAULT '',
          title TEXT, year TEXT, types TEXT, source TEXT, url TEXT, has_abstract INTEGER);
        CREATE INDEX IF NOT EXISTS idx_records_doi ON records(doi) WHERE doi != '';
        CREATE TABLE IF NOT EXISTS library_upstream_ids (
          upstream_id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
        """
    )
    conn.commit()
    return conn


def build_library_ids(conn: sqlite3.Connection, logger) -> int:
    """扫描 full-unification source_links 侧表（source=AGRIS-ODS）→ upstream_id 集。"""
    shards = sorted((REPO / "data/interim/full-unification/full-20261008-v3"
                     / ".source_links.jsonl.shards").glob("*.jsonl"))
    logger.info("library id scan: %d shards", len(shards))
    n_ins = 0
    for sh in shards:
        with sh.open("r", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                if r.get("source") != "AGRIS-ODS":
                    continue
                uid = (r.get("upstream_id") or "").strip()
                if not uid:
                    continue
                try:
                    conn.execute("INSERT OR IGNORE INTO library_upstream_ids VALUES (?)", (uid,))
                    n_ins += 1
                except sqlite3.IntegrityError:
                    pass
        conn.commit()
        logger.info("  %s done, +%d ids", sh.name, n_ins)
    return n_ins


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--library", action="store_true", help="同时构建库内 AGRIS upstream_id 集")
    ap.add_argument("--limit-files", type=int, default=0, help="校准模式：只解析前 N 个文件")
    args = ap.parse_args()

    cfg = load_config()
    rd = run_dirs(cfg, "agris-ods")
    logger = log_setup("extract_agris_dois", rd["logs"])
    db_path = rd["interim"] / "_agris_ods.sqlite"
    conn = init_db(db_path)

    done = {row[0] for row in conn.execute("SELECT file FROM files_done")}
    xml_files = sorted((REPO / cfg["agris_ods"]["local_dir"]).glob("AGRIS.ODS.*.xml"))
    todo = [p for p in xml_files if p.name not in done]
    if args.limit_files:
        todo = todo[: args.limit_files]
    logger.info("local files=%d done=%d todo=%d", len(xml_files), len(done), len(todo))

    total_new = 0
    for i, p in enumerate(todo, 1):
        recs = parse_file(p)
        before = conn.execute("SELECT changes()").fetchone()[0]
        for r in recs:
            conn.execute(
                "INSERT OR IGNORE INTO records (agris_id,file,doi,title,year,types,source,url,"
                "has_abstract) VALUES (?,?,?,?,?,?,?,?,?)",
                (r["agris_id"], p.name, r["doi"], r["title"][:600], r["year"], r["types"],
                 r["source"], r["url"], r["has_abstract"]),
            )
        conn.execute("INSERT OR REPLACE INTO files_done VALUES (?,?,?)",
                     (p.name, len(recs), now_iso()))
        conn.commit()
        total_new += len(recs)
        if i % 50 == 0:
            logger.info("  %d/%d files, +%d records", i, len(todo), total_new)

    total_records = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    with_doi = conn.execute("SELECT COUNT(*) FROM records WHERE doi != ''").fetchone()[0]
    doi_count = conn.execute(
        "SELECT COUNT(DISTINCT doi) FROM records WHERE doi != ''").fetchone()[0]
    with_abs = conn.execute("SELECT COUNT(*) FROM records WHERE has_abstract=1").fetchone()[0]
    logger.info("parsed: records=%d with_doi=%d distinct_doi=%d with_abstract=%d",
                total_records, with_doi, doi_count, with_abs)

    # DOI 工作清单 parquet
    dois = [row[0] for row in conn.execute(
        "SELECT DISTINCT doi FROM records WHERE doi != '' ORDER BY doi")]
    n = write_parquet([{"doi": d} for d in dois],
                      rd["interim"] / "agris_doi_worklist.parquet", ["doi"])
    logger.info("doi worklist parquet rows=%d", n)

    if args.library:
        n_ins = build_library_ids(conn, logger)
        lib_n = conn.execute("SELECT COUNT(*) FROM library_upstream_ids").fetchone()[0]
        logger.info("library upstream ids: +%d inserted, table=%d", n_ins, lib_n)

    summary = {
        "generated_at": now_iso(),
        "xml_files_total": len(xml_files),
        "files_parsed_this_run": len(todo),
        "records_total": total_records,
        "records_with_doi": with_doi,
        "distinct_dois": doi_count,
        "records_with_abstract": with_abs,
        "library_upstream_ids": (conn.execute(
            "SELECT COUNT(*) FROM library_upstream_ids").fetchone()[0] if args.library else None),
        "db": str(db_path),
    }
    (rd["interim"] / "extract_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
