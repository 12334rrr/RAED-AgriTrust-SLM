"""OpenAlex OA 元数据对齐 + OA 全文下载（AGRIS DOI 工作清单）。

背景：Unpaywall 已停发免费全量转储（snapshot 改 api_key 制，见 configs/crawl_config.yaml
unpaywall 注释），OpenAlex 摄取 Unpaywall 数据且免费，故本脚本承担数据源 B+C 职责。

子命令：
  lookup    --dry-run | --resume   批量查询 DOI（filter=doi:...|... 50 个/请求，
                                   polite pool ≤10 req/s 带 mailto）
  download  --dry-run | --resume [--limit N]
                                   下载 OA 全文（PDF/HTML）到 data/fulltext/openalex/

红线：下载 PDF 遵守出版方许可，仅研究用途，不再分发；license/host_type 入库。
计数全部来自实际响应与文件。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _acquire_common import (  # noqa: E402
    REPO, ApiCache, Checkpoint, FetchError, HostRateLimiter, doi_norm, log_setup,
    load_config, now_iso, polite_fetch, run_dirs, sha256_hex, write_parquet,
)

PARQUET_FIELDS = [
    "doc_id", "title", "abstract", "doi", "license", "oa_status", "oa_url",
    "local_path", "source_db", "evidence_level", "crawl_time", "source_id",
]


def init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS works (
          doi TEXT PRIMARY KEY, is_oa INTEGER, oa_status TEXT,
          license TEXT, best_pdf_url TEXT, best_landing_url TEXT,
          host_type TEXT, publisher TEXT, journal_name TEXT,
          title TEXT, year TEXT, work_type TEXT, cited_by INTEGER, queried_at TEXT);
        CREATE TABLE IF NOT EXISTS batch_done (
          batch_index INTEGER PRIMARY KEY, n_dois INTEGER, n_hits INTEGER, at TEXT);
        CREATE TABLE IF NOT EXISTS dl_status (
          doi TEXT PRIMARY KEY, url TEXT, status TEXT, http_status INTEGER,
          bytes INTEGER, local_path TEXT, reason TEXT, attempts INTEGER DEFAULT 1,
          updated_at TEXT);
        CREATE TABLE IF NOT EXISTS blocked_hosts (host TEXT PRIMARY KEY, reason TEXT, at TEXT);
        """
    )
    conn.commit()
    return conn


def load_worklist(rd: dict) -> list[str]:
    import pyarrow.parquet as pq

    p = rd["interim"].parent / "agris-ods" / "agris_doi_worklist.parquet"
    if not p.exists():
        return []
    t = pq.read_table(p)
    return [str(x) for x in t.column("doi").to_pylist()]


def pending_dois(conn: sqlite3.Connection, dois: list[str]) -> list[str]:
    have = {row[0] for row in conn.execute("SELECT doi FROM works")}
    return [d for d in dois if d not in have]


def cmd_lookup(cfg: dict, rd: dict, cache: ApiCache, conn: sqlite3.Connection,
               logger, dry_run: bool, resume: bool, workers: int = 4) -> int:
    worklist = load_worklist(rd)
    if not worklist:
        print(json.dumps({"error": "worklist_missing_or_empty",
                          "hint": "先运行 scripts/extract_agris_dois.py"},
                         ensure_ascii=False))
        return 1
    todo = pending_dois(conn, worklist)
    batch_n = int(cfg["openalex"]["batch_doi_per_request"])
    n_batches = -(-len(todo) // batch_n)
    est_min = round(n_batches * float(cfg["openalex"]["max_rps"]) ** -1 / 60, 1)
    print(json.dumps({
        "mode": "dry-run" if dry_run else "lookup",
        "worklist_dois": len(worklist),
        "already_queried": len(worklist) - len(todo),
        "to_query": len(todo),
        "batches": n_batches,
        "estimated_minutes": est_min,
        "politeness": f"<={cfg['openalex']['max_rps']} rps with mailto",
    }, ensure_ascii=False, indent=1))
    if dry_run:
        return 0
    mailto = cfg["openalex"]["mailto"]
    limiter = _oa_limiter(cfg)
    base = cfg["openalex"]["api"]
    ck = Checkpoint(rd["interim"] / "_openalex_lookup_checkpoint.json")
    hits = 0

    def _fetch(b: int) -> tuple[int, list[dict] | None]:
        """worker：只发请求/读缓存，不做 sqlite 写（conn 单线程用）。"""
        chunk = todo[b * batch_n: (b + 1) * batch_n]
        filt = "doi:" + "|".join(urllib.parse.quote(d) for d in chunk)
        url = (f"{base}/works?filter={filt}&per-page=200&mailto={mailto}"
               f"&select=doi,open_access,best_oa_location,title,publication_year,type,"
               f"cited_by_count,primary_location")
        key = "openalex:batch:" + sha256_hex(filt.encode())
        cached = cache.get(key)
        if cached is not None:
            return b, (cached.get("results") or [])
        try:
            body = polite_fetch(url, cfg=cfg, limiter=limiter, binary=False, timeout_s=60)
            data = json.loads(body)
            cache.put(key, data)
            return b, (data.get("results") or [])
        except FetchError as exc:
            logger.warning("batch=%d failed reason=%s status=%s — 记录并跳过",
                           b, exc.reason, exc.status)
            return b, None
        except Exception as exc:  # noqa: BLE001 — 单批异常不拖死全局
            logger.warning("batch=%d unexpected=%s — 记录并跳过", b, repr(exc)[:120])
            return b, None

    from concurrent.futures import ThreadPoolExecutor, as_completed

    n_err = 0
    # resume 语义修正：todo 基于未查 DOI 重算，批次序号与历史 checkpoint 不对应，
    # 故始终从 0 扫（已完成 DOI 被 pending_dois 过滤，缓存让重复批零成本）。
    start_batch = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_fetch, b) for b in range(start_batch, n_batches)]
        for fut in as_completed(futures):
            try:
                b, results = fut.result()
            except Exception as exc:  # noqa: BLE001
                logger.warning("future error %s", repr(exc)[:120])
                continue
            if results is None:
                conn.execute("INSERT OR REPLACE INTO batch_done VALUES (?,?,?,?)",
                             (b, batch_n, -1, now_iso()))
                conn.commit()
                n_err += 1
                ck.data["next_batch"] = b + 1
                ck.save()
                continue
            n_hit = 0
            for w in results:
                doi = doi_norm(str(w.get("doi") or ""))
                if not doi:
                    continue
                oa = w.get("open_access") or {}
                best = w.get("best_oa_location") or {}
                primary = w.get("primary_location") or {}
                src = primary.get("source") or {}
                conn.execute(
                    """INSERT OR REPLACE INTO works (doi,is_oa,oa_status,license,best_pdf_url,
                       best_landing_url,host_type,publisher,journal_name,title,year,work_type,
                       cited_by,queried_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (doi, int(bool(oa.get("is_oa"))), oa.get("oa_status") or "",
                     (best.get("license") or primary.get("license") or ""),
                     best.get("pdf_url") or "", best.get("landing_page_url") or "",
                     best.get("host_type") or "", src.get("publisher_name") or "",
                     src.get("display_name") or "", w.get("title") or "",
                     str(w.get("publication_year") or ""), w.get("type") or "",
                     int(w.get("cited_by_count") or 0), now_iso()))
                n_hit += 1
            # 查过但未返回的 DOI 记为 not_found（0 命中也要落库，保证覆盖率分母完整）
            returned = {doi_norm(str(w.get("doi") or "")) for w in results}
            chunk = todo[b * batch_n: (b + 1) * batch_n]
            for d in chunk:
                if doi_norm(d) not in returned:
                    conn.execute(
                        "INSERT OR REPLACE INTO works (doi,is_oa,queried_at) VALUES (?,0,?)",
                        (doi_norm(d), now_iso()))
            conn.execute("INSERT OR REPLACE INTO batch_done VALUES (?,?,?,?)",
                         (b, len(chunk), n_hit, now_iso()))
            conn.commit()
            hits += n_hit
            done_count = b + 1 - start_batch
            if done_count % 100 == 0:
                logger.info("batch %d/%d hits_so_far=%d err=%d", done_count,
                            n_batches - start_batch, hits, n_err)
            ck.data["next_batch"] = b + 1
            ck.save()
    n_oa = conn.execute("SELECT COUNT(*) FROM works WHERE is_oa=1").fetchone()[0]
    n_all = conn.execute("SELECT COUNT(*) FROM works").fetchone()[0]
    # OA 覆盖率实测（AGRIS DOI 工作清单口径）
    cov = {"worklist_dois": len(worklist), "queried_records": n_all,
           "is_oa": n_oa, "oa_coverage": round(n_oa / len(worklist), 4) if worklist else None,
           "by_status": dict(conn.execute(
               "SELECT oa_status, COUNT(*) FROM works WHERE is_oa=1 GROUP BY oa_status").fetchall())}
    write_parquet(
        [dict(zip(["doi", "is_oa", "oa_status", "license", "best_pdf_url",
                   "best_landing_url", "host_type", "publisher", "journal_name", "title",
                   "year", "work_type", "cited_by"], row))
         for row in conn.execute("SELECT doi,is_oa,oa_status,license,best_pdf_url,"
                                 "best_landing_url,host_type,publisher,journal_name,title,"
                                 "year,work_type,cited_by FROM works")],
        rd["interim"] / "openalex_oa_alignment.parquet",
        ["doi", "is_oa", "oa_status", "license", "best_pdf_url", "best_landing_url",
         "host_type", "publisher", "journal_name", "title", "year", "work_type", "cited_by"])
    (rd["interim"] / "oa_coverage_summary.json").write_text(
        json.dumps(cov, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(cov, ensure_ascii=False, indent=1))
    return 0


_OA_RL = {}


def _oa_limiter(cfg: dict):
    from _acquire_common import RateLimiter

    if "oa" not in _OA_RL:
        _OA_RL["oa"] = RateLimiter(1.0 / float(cfg["openalex"]["max_rps"]))
    return _OA_RL["oa"]


def cmd_download(cfg: dict, rd: dict, cache: ApiCache, conn: sqlite3.Connection,
                 logger, dry_run: bool, resume: bool, limit: int) -> int:
    ft_dir = rd["fulltext"]
    limiter = HostRateLimiter(float(cfg["rate_limit"]["fulltext_download"]),
                              float(cfg["rate_limit"]["per_host_min_interval"]))
    allow = set(cfg["openalex"]["oa_status_allow"])
    rows = conn.execute(
        """SELECT doi, best_pdf_url, best_landing_url, license FROM works
           WHERE is_oa=1 AND (best_pdf_url != '' OR best_landing_url != '')
             AND oa_status IN (""" + ",".join("?" * len(allow)) + ")",
        sorted(allow)).fetchall()
    done = {row[0] for row in conn.execute(
        "SELECT doi FROM dl_status WHERE status='ok'")}
    rows = [r for r in rows if r[0] not in done]
    blocked = {row[0] for row in conn.execute("SELECT host FROM blocked_hosts")}
    cand = []
    for doi, pdf, landing, lic in rows:
        url = pdf or landing
        host = urllib.parse.urlsplit(url).netloc.lower()
        if host in blocked:
            continue
        cand.append((doi, url, lic))
    print(json.dumps({"mode": "dry-run" if dry_run else "download",
                      "oa_candidates": len(rows), "after_blocked": len(cand),
                      "estimated_minutes": round(len(cand) * float(
                          cfg["rate_limit"]["fulltext_download"]) / 60, 1)},
                     ensure_ascii=False, indent=1))
    if dry_run or not cand:
        return 0
    ok = fail = 0
    for doi, url, lic in cand:
        ext = ".pdf" if (url.lower().endswith(".pdf") or "pdf" in urllib.parse.urlsplit(
            url).path.lower()) else ".html"
        dest = ft_dir / (doi.replace("/", "_")[:80] + ext)
        status, http, reason = "failed", None, ""
        try:
            body = polite_fetch(url, cfg=cfg, limiter=limiter, binary=True, timeout_s=120,
                                max_attempts=3)
            if body[:5] == b"%PDF-":
                dest = dest.with_suffix(".pdf")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            status = "ok"
            ok += 1
        except FetchError as exc:
            status, reason = ("blocked" if exc.reason == "forbidden" else "failed"), exc.reason
            if exc.reason == "forbidden":
                conn.execute("INSERT OR REPLACE INTO blocked_hosts VALUES (?,?,?)",
                             (urllib.parse.urlsplit(url).netloc.lower(),
                              "403/401 forbidden", now_iso()))
            fail += 1
        conn.execute(
            """INSERT OR REPLACE INTO dl_status (doi,url,status,http_status,bytes,local_path,
               reason,attempts,updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
            (doi, url, status, http, len(body) if status == "ok" else 0,
             str(dest) if status == "ok" else "", reason, 1, now_iso()))
        conn.commit()
        if ok and ok % 100 == 0:
            logger.info("progress ok=%d fail=%d", ok, fail)
        if limit and (ok + fail) >= limit:
            logger.info("reached --limit=%d", limit)
            break
    # 输出：OA 全文命中记录（evidence_level=fulltext）
    out = []
    for row in conn.execute(
            """SELECT w.doi,w.title,w.license,w.oa_status,w.best_pdf_url,s.local_path
               FROM works w JOIN dl_status s ON s.doi=w.doi WHERE s.status='ok'"""):
        out.append({
            "doc_id": "openalex-" + sha256_hex(row[0].encode())[:16],
            "title": row[1], "abstract": "", "doi": row[0], "license": row[2] or "unknown",
            "oa_status": row[3], "oa_url": row[4] or "", "local_path": row[5],
            "source_db": "OpenAlex", "evidence_level": "fulltext", "crawl_time": now_iso(),
            "source_id": "openalex-oa-publisher",
        })
    n = write_parquet(out, rd["interim"] / "openalex_fulltext_records.parquet", PARQUET_FIELDS)
    print(json.dumps({"downloaded_this_run": ok, "failed_this_run": fail, "parquet_rows": n},
                     ensure_ascii=False, indent=1))
    return 0


def main() -> int:
    import faulthandler

    faulthandler.dump_traceback_later(300, repeat=True, file=sys.stderr)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["lookup", "download"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    cfg = load_config()
    rd = run_dirs(cfg, "openalex")
    logger = log_setup(f"download_openalex.{args.command}", rd["logs"])
    cache = ApiCache(rd["interim"] / "_openalex_cache.sqlite")
    conn = init_db(rd["interim"] / "_openalex_state.sqlite")
    if args.command == "lookup":
        rc = cmd_lookup(cfg, rd, cache, conn, logger, args.dry_run, args.resume)
    else:
        rc = cmd_download(cfg, rd, cache, conn, logger, args.dry_run, args.resume, args.limit)
    cache.close()
    conn.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
